"""标注管理 API"""
import shutil
from pathlib import Path
import uuid
from datetime import datetime
import json
from fastapi import APIRouter, HTTPException, Query, Header, Response
from fastapi.responses import PlainTextResponse
from typing import Optional, Literal, Annotated
from pydantic import BaseModel, Field

from web.database import get_db
from web.models import LabelUpsert
from web.services.export import export_csv
from web.services.gt_annotation_review import (
    Comparison, EvidencePending, ReviewConflict, blocked_ai_grades, comparable, complete, same_entry, saved_system_entry, saved_system_grades,
)
from web.services.gt_query import DIMENSIONS
from web.services.label_history import fingerprint, payload

router = APIRouter(prefix="/api", tags=["labels"])


@router.put("/stocks/{stock_id}/label")
def upsert_label(stock_id: str, req: LabelUpsert, from_page: Optional[str] = Query(None),
                 if_match: Annotated[Optional[str], Header(alias='If-Match')] = None,
                 revision_reason: Annotated[Optional[str], Header(alias='X-Label-Revision-Reason', max_length=500)] = None):
    now = datetime.now().isoformat()

    with get_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        # 确认源股票存在
        source = conn.execute("SELECT * FROM stocks WHERE id=?", (stock_id,)).fetchone()
        if not source:
            raise HTTPException(404, "股票不存在")

        # 品种库标注 → 创建/复用快照记录
        if from_page == 'universe':
            if source['is_gt_sample'] or source['end_date'] is not None:
                raise HTTPException(400, '只有品种库记录可以创建快照')
            # end_date 取数据最后时间（updated_at），而非当前系统时间
            data_time = source['kline_end_time']
            if not data_time:
                raise HTTPException(400, '请先完成分析，再保存标注快照')
            data_date = snapshot_cutoff(source['market'],data_time)
            target_stock_id = _get_or_create_snapshot(conn, source, data_date, data_time)
        else:
            target_stock_id = stock_id

        from web.services.label_history import fingerprint, record
        before = conn.execute('SELECT * FROM labels WHERE stock_id=?', (target_stock_id,)).fetchone()
        if if_match is not None and if_match != '"'+fingerprint(before)+'"':
            raise HTTPException(412, '标注已经变化，请刷新后核对；本次未覆盖当前人工标注')

        if req.group_note is not None and (source['is_gt_sample'] or from_page == 'universe'):
            note = req.group_note.strip()
            if note:
                conn.execute('INSERT INTO gt_group_notes(stock_id,note) VALUES(?,?) '
                             'ON CONFLICT(stock_id) DO UPDATE SET note=excluded.note',
                             (target_stock_id, note))
            else:
                conn.execute('DELETE FROM gt_group_notes WHERE stock_id=?', (target_stock_id,))
            if req.model_fields_set == {'group_note'} and from_page != 'universe':
                return {'message': '分组备注已保存'}
        from web.services.gt_query import has_human
        if not has_human(req.model_dump()):
            conn.execute('DELETE FROM labels WHERE stock_id=?', (target_stock_id,))
            record(conn, target_stock_id, before, None, revision_reason)
            conn.execute('UPDATE stocks SET updated_at=? WHERE id=?', (now, target_stock_id))
            return {'message': '人工标注已清除', **({'new_stock_id': target_stock_id} if from_page == 'universe' else {})}

        corrections = blocked_ai_grades(req.model_dump()) if source['is_gt_sample'] or from_page == 'universe' else {}
        if corrections:
            req = req.model_copy(update=corrections)
            revision_reason = revision_reason or 'AI 标注按正式六维止步规则保存'
        save_label_values(conn, target_stock_id, req, now, before, revision_reason)

    corrected = {'corrected_grades': corrections} if corrections else {}
    if from_page == 'universe':
        return {"message": "标注快照已保存", "new_stock_id": target_stock_id, **corrected}
    return {"message": "标注已保存", **corrected}



def save_label_values(conn, target_stock_id, req, now, before, revision_reason):
    """Save an effective label and its revision in the caller's transaction."""
    from web.services.label_history import record

    if before:
        conn.execute("""
            UPDATE labels SET
                dl_grade=?, dl_note=?,
                pt_grade=?, pt_note=?,
                lk_grade=?, lk_note=?,
                sf_grade=?, sf_note=?,
                ty_grade=?, ty_note=?,
                dn_grade=?, dn_note=?,
                verdict=?, reason=?,
                updated_at=?
            WHERE stock_id=?
        """, (
            req.dl_grade, req.dl_note,
            req.pt_grade, req.pt_note,
            req.lk_grade, req.lk_note,
            req.sf_grade, req.sf_note,
            req.ty_grade, req.ty_note,
            req.dn_grade, req.dn_note,
            req.verdict, req.reason,
            now, target_stock_id,
        ))
    else:
        label_id = str(uuid.uuid4())
        conn.execute("""
            INSERT INTO labels (
                id, stock_id,
                dl_grade, dl_note,
                pt_grade, pt_note,
                lk_grade, lk_note,
                sf_grade, sf_note,
                ty_grade, ty_note,
                dn_grade, dn_note,
                verdict, reason,
                created_at, updated_at
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
        """, (
            label_id, target_stock_id,
            req.dl_grade, req.dl_note,
            req.pt_grade, req.pt_note,
            req.lk_grade, req.lk_note,
            req.sf_grade, req.sf_note,
            req.ty_grade, req.ty_note,
            req.dn_grade, req.dn_note,
            req.verdict, req.reason,
            now, now,
        ))

    conn.execute("UPDATE stocks SET updated_at=? WHERE id=?", (now, target_stock_id))
    after = conn.execute('SELECT * FROM labels WHERE stock_id=?', (target_stock_id,)).fetchone()
    record(conn, target_stock_id, before, after, revision_reason)
    return after


def snapshot_cutoff(market, value):
    from zoneinfo import ZoneInfo
    stamp=datetime.fromisoformat(value)
    if stamp.tzinfo is not None:
        stamp=stamp.astimezone(ZoneInfo({'cn':'Asia/Shanghai','hk':'Asia/Hong_Kong','us':'America/New_York'}[market])).replace(tzinfo=None)
    return stamp.isoformat(sep=' ',timespec='seconds')

def _get_or_create_snapshot(conn, source, end_date: str, data_time: str, refresh_existing=False, source_type='universe_snapshot') -> str:
    """品种库标注时，获取或创建快照 stock 记录。返回快照 stock_id。"""
    source = dict(source)
    symbol = source['symbol']
    existing = conn.execute('SELECT id FROM stocks WHERE symbol=? AND market=? AND end_date=? AND gt_source_key IS NULL',(symbol,source['market'],end_date)).fetchone()
    if existing and not refresh_existing:
        return existing['id']
    chart = source.get('chart_path')
    if chart and Path(chart).is_file():
        from web import config
        destination = Path(config.CHARTS_DIR) / f"{symbol}_snapshot_{uuid.uuid4().hex}.png"
        destination.parent.mkdir(parents=True,exist_ok=True)
        shutil.copy2(chart,destination)
        source['chart_path'] = str(destination)

    if existing:
        # 更新快照的算法数据为品种库最新
        conn.execute("""
            UPDATE stocks SET
                symbol_name=?, market=?, score_card_json=?, chart_path=?,
                dl_grade=?, pt_grade=?, lk_grade=?,
                sf_grade=?, ty_grade=?, dn_grade=?,
                conclusion=?, position_size=?,
                analyzed_at=?, updated_at=?, kline_end_time=?
            WHERE id=?
        """, (
            source['symbol_name'], source['market'],
            source['score_card_json'], source['chart_path'],
            source['dl_grade'], source['pt_grade'], source['lk_grade'],
            source['sf_grade'], source['ty_grade'], source['dn_grade'],
            source['conclusion'], source['position_size'],
            source['analyzed_at'], data_time, data_time,
            existing['id'],
        ))
        return existing['id']

    # 创建新快照
    snapshot_id = str(uuid.uuid4())
    conn.execute("""
        INSERT INTO stocks (
            id, symbol, symbol_name, market, end_date,
            watch_status, source_type, status,is_gt_sample,
            score_card_json, chart_path,
            dl_grade, pt_grade, lk_grade,
            sf_grade, ty_grade, dn_grade,
            conclusion, position_size,
            created_at, updated_at, analyzed_at, kline_end_time
        ) VALUES (?,?,?,?,?, 'none',?,'completed',1, ?,?, ?,?,?, ?,?,?, ?,?, ?,?,?,?)
    """, (
        snapshot_id, symbol, source['symbol_name'], source['market'], end_date, source_type,
        source['score_card_json'], source['chart_path'],
        source['dl_grade'], source['pt_grade'], source['lk_grade'],
        source['sf_grade'], source['ty_grade'], source['dn_grade'],
        source['conclusion'], source['position_size'],
        data_time, data_time, source['analyzed_at'], data_time,
    ))
    return snapshot_id


@router.get("/stocks/{stock_id}/label")
def get_label(stock_id: str, response: Response = None):
    with get_db() as conn:
        row = conn.execute("SELECT * FROM labels WHERE stock_id=?", (stock_id,)).fetchone()
    if response is not None:
        from web.services.label_history import fingerprint
        response.headers['ETag'] = '"'+fingerprint(row)+'"'
    if not row:
        return None
    return {
        'dl_grade': row['dl_grade'], 'dl_note': row['dl_note'],
        'pt_grade': row['pt_grade'], 'pt_note': row['pt_note'],
        'lk_grade': row['lk_grade'], 'lk_note': row['lk_note'],
        'sf_grade': row['sf_grade'], 'sf_note': row['sf_note'],
        'ty_grade': row['ty_grade'], 'ty_note': row['ty_note'],
        'dn_grade': row['dn_grade'], 'dn_note': row['dn_note'],
        'verdict': row['verdict'], 'reason': row['reason'],
    }


class AnnotationReviewUpdate(BaseModel):
    action: Literal['doubtful', 'accurate', 'save', 'compare', 'resolve', 'clear']
    revision: int | None
    label_etag: str
    cutoff: str | None
    human: LabelUpsert | None = None
    system_grades: dict[str, str] | None = None
    system_entry: dict | None = None
    ai: LabelUpsert | None = None
    note: str = Field(default='', max_length=4000)


def _annotation_review_context(conn, stock_id):
    stock = conn.execute('SELECT COALESCE(kline_end_time,end_date) FROM stocks WHERE id=? AND is_gt_sample=1',
                         (stock_id,)).fetchone()
    if stock is None:
        raise HTTPException(404, '仅 GT 库样本可复核')
    label = conn.execute('SELECT * FROM labels WHERE stock_id=?', (stock_id,)).fetchone()
    current = conn.execute(
        'SELECT * FROM gt_annotation_reviews WHERE stock_id=? ORDER BY id DESC LIMIT 1', (stock_id,)
    ).fetchone()
    return stock[0], label, current


def _annotation_review_response(conn, stock_id, cutoff, label, current):
    state = conn.execute('SELECT status FROM gt_annotation_review_tags WHERE stock_id=?', (stock_id,)).fetchone()
    history = conn.execute("""
        SELECT human_json, note, created_at FROM gt_annotation_reviews
        WHERE stock_id=? AND status='resolved' AND note!='' ORDER BY id DESC
    """, (stock_id,)).fetchall()
    human = json.loads(current['human_json']) if current and current['status'] != 'resolved' and current['human_json'] else None
    review_entry = human.pop('system_entry', None) if human is not None else None
    return {
        'revision': current['id'] if current else None,
        'status': state['status'] if state else None,
        'cutoff': cutoff,
        'label_etag': fingerprint(label),
        'ai': payload(label),
        'human': human,
        'system_entry': saved_system_entry(stock_id),
        'review_entry': review_entry,
        'review_cutoff': current['cutoff'] if current and current['status'] != 'resolved' else None,
        'history': [
            {'human': json.loads(row['human_json']), 'note': row['note'], 'created_at': row['created_at']}
            for row in history
        ],
    }


@router.get('/stocks/{stock_id}/annotation-review')
def get_annotation_review(stock_id: str):
    with get_db() as conn:
        context = _annotation_review_context(conn, stock_id)
        return _annotation_review_response(conn, stock_id, *context)


@router.post('/stocks/{stock_id}/annotation-review')
def update_annotation_review(stock_id: str, req: AnnotationReviewUpdate):
    def checked_context(conn):
        cutoff, label, current = _annotation_review_context(conn, stock_id)
        revision = current['id'] if current else None
        if (req.revision, req.label_etag, req.cutoff) != (revision, fingerprint(label), cutoff):
            raise HTTPException(409, '样本或标注已变化，请刷新后重新核对')
        return cutoff, label, current

    def check_system(conn=None):
        try:
            system = saved_system_grades(stock_id, comparison=comparison, conn=conn)
        except EvidencePending as exc:
            raise HTTPException(503, str(exc)) from exc
        except ReviewConflict as exc:
            raise HTTPException(409, str(exc)) from exc
        if not comparable(system) or req.system_grades != system:
            raise HTTPException(409, '系统评级已变化，请刷新后重新核对')
        return system

    comparison = None
    if req.action == 'compare' and req.system_grades is not None and req.human is not None:
        with get_db() as conn:
            checked_context(conn)
        comparison = Comparison(req.system_entry, req.system_grades)
        check_system()

    now = datetime.now().isoformat()
    with get_db() as conn:
        conn.execute('BEGIN IMMEDIATE')
        cutoff, label, current = checked_context(conn)
        doubtful = current is not None and current['status'] == 'doubtful'
        human_json = current['human_json'] if current and current['status'] != 'resolved' else None
        status, note = req.action, ''
        if req.action == 'accurate':
            raise HTTPException(422, '请在人工标注中保存与系统一致的六维评级')
        elif req.action in ('save', 'compare'):
            if req.action == 'save' and not doubtful:
                raise HTTPException(409, '请先标为结果存疑')
            if req.human is None:
                raise HTTPException(422, '请填写至少一个评级或复核说明')
            grades = {field: getattr(req.human, field) or None for field in DIMENSIONS}
            reason = req.human.reason.strip()
            if not any(grades.values()) and not reason:
                raise HTTPException(422, '请填写至少一个评级或复核说明')
            status = 'doubtful'
            human = {**grades, 'reason': reason}
            if comparison is not None:
                system = check_system(conn)
                if grades == system:
                    status = 'accurate'
                if comparison.verified_entry is not None:
                    human['system_entry'] = comparison.verified_entry
            elif 'system_entry' in req.model_fields_set:
                system_entry = saved_system_entry(stock_id)
                if not same_entry(req.system_entry, system_entry):
                    raise HTTPException(409, '系统评估入口已变化，请刷新后重新核对')
                if system_entry:
                    human['system_entry'] = system_entry
            human_json = json.dumps(human, ensure_ascii=False)
        elif req.action == 'resolve':
            if not doubtful or not human_json or current['cutoff'] != cutoff:
                raise HTTPException(409, '请先保存当前冻结时点的人工标注或复核说明')
            human = json.loads(human_json)
            ai = req.ai.model_dump() if req.ai else label
            corrections = blocked_ai_grades(ai) if req.ai else {}
            if corrections:
                ai.update(corrections)
            note = req.note.strip()
            if not note:
                raise HTTPException(422, '请记录本次复核的结论')
            if not complete(ai):
                raise HTTPException(409, '请先补齐 AI 标注六维')
            if any(human.get(field) and ai[field] != human[field] for field in DIMENSIONS):
                raise HTTPException(409, '已填写的人工评级与 AI 仍有分歧，已保留存疑')
            if req.ai:
                label = save_label_values(conn, stock_id, req.ai.model_copy(update=corrections), now, label, note)
            status = 'resolved'
        elif req.action == 'clear':
            if current is None or current['status'] not in ('doubtful', 'accurate'):
                return _annotation_review_response(conn, stock_id, cutoff, label, current)
            # An empty conclusion closes the status without declaring the review resolved.
            # Keep the saved draft on its original cutoff for a later reopening.
            status = 'resolved'
            cutoff = current['cutoff']
        elif doubtful:
            return _annotation_review_response(conn, stock_id, cutoff, label, current)
        elif current and current['status'] == 'resolved' and not current['note'] and current['cutoff'] == cutoff:
            human_json = current['human_json']

        conn.execute("""
            INSERT INTO gt_annotation_reviews(stock_id,status,human_json,cutoff,label_updated_at,note,created_at)
            VALUES(?,?,?,?,?,?,?)
        """, (stock_id, status, human_json, cutoff, label['updated_at'] if label else None, note, now))
        result = _annotation_review_response(conn, stock_id, *_annotation_review_context(conn, stock_id))
        if comparison and not same_entry(comparison.verified_entry, result['system_entry']):
            raise HTTPException(409, '系统评估入口已变化，请刷新后重新核对')
        return result


@router.get("/export")
def export(tag_id: Optional[str] = Query(None), tag: Optional[str] = Query(None),
           exclude_tag: Optional[str] = Query(None),
           label_status: Optional[str] = Query(None), market: Optional[str] = Query(None),
           human_unlabeled: bool = Query(False), include_test: bool = Query(False),
           status: Optional[str] = Query(None), search: Optional[str] = Query(None),
           dl: Optional[str] = Query(None), pt: Optional[str] = Query(None),
           lk: Optional[str] = Query(None), sf: Optional[str] = Query(None),
           ty: Optional[str] = Query(None), dn: Optional[str] = Query(None),
           rating_source: Literal['effective','system','human'] = Query('effective'),
           sort_field: Literal['symbol','symbol_name','kline_end_time','created_at','end_date'] = Query('kline_end_time'),
           sort_order: Literal['asc','desc'] = Query('desc')):
    from urllib.parse import quote
    with get_db() as conn:
        filename = "labels_all.csv"
        if tag_id:
            tag_row = conn.execute("SELECT name FROM tags WHERE id=?", (tag_id,)).fetchone()
            if not tag_row:
                raise HTTPException(404, "标签不存在")
            filename = f"labels_{tag_row['name']}.csv"
        try:
            criteria = {
                'tag':tag, 'exclude_tag':exclude_tag, 'label_status':label_status, 'market':market, 'status':status,
                'search':search, 'dl':dl, 'pt':pt, 'lk':lk, 'sf':sf, 'ty':ty, 'dn':dn,
                'rating_source':rating_source, 'human_unlabeled':human_unlabeled}
            test_rows = []
            if include_test and not tag_id:
                from web.routes.gt_holdout import library_rows
                test_rows = library_rows(**criteria)
            csv_content = export_csv(conn, tag_id, filters=criteria, sort_field=sort_field,
                                     sort_order=sort_order, test_rows=test_rows)
        except ValueError as error:
            raise HTTPException(422, str(error))

    # RFC 5987: 用 filename* 支持非 ASCII 文件名
    encoded = quote(filename, safe='')
    return PlainTextResponse(
        content=csv_content,
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{encoded}"}
    )


@router.post('/export/sync')
def retry_csv_projection():
    from web.services.export import sync_csv_projection, projection_status
    try:
        sync_csv_projection(force=True)
    except OSError:
        raise HTTPException(503,'标注已保存在数据库，CSV 文件暂时无法写入')
    return {'ok':True, **projection_status()}
