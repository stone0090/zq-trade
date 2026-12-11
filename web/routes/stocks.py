"""股票管理 API"""
import json
import uuid
from pathlib import Path
from datetime import datetime
from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse
from typing import Optional, Literal

from web.database import get_db
from web.models import StockListItem, StockDetail, StockImport, StockUpdate, BatchUpdate, ImportResult, AnalysisProgress
from web import config
from web.services.analysis import get_progress
from web.services.analysis_tasks import get_task_manager, TaskConflict, QueueFull

router = APIRouter(prefix="/api/stocks", tags=["stocks"])


def _stock_decision(row, card):
    if card and (card.get('gt_cutoff_revision') or {}).get('reanalysis_pending'):
        return None
    from core.decision import decision_for_result
    if card and card.get('decision'):
        return card['decision']
    if not card and not any(row[d] for d in ('dl_grade','pt_grade','lk_grade','sf_grade','ty_grade','dn_grade')):
        return None
    return decision_for_result({'score_card':card or {},
        'grades':{d:row[d] for d in ('dl_grade','pt_grade','lk_grade','sf_grade','ty_grade','dn_grade')},
        'position_size':row['position_size'], 'last_data_time':row['kline_end_time'],
        'engine':(card or {}).get('analysis_metadata',{}).get('engine','rules')},historical=True)


@router.get('/{stock_id}/rating/cached-basis')
def cached_gt_rating_basis(stock_id: uuid.UUID, input_sha: str):
    from web.routes.gt_rule_versions import bound_rating
    from web.services.gt_rating_basis import saved

    snapshot, rated = bound_rating(stock_id, input_sha)
    try:
        cached = saved(config.CHARTS_DIR, snapshot, rated)
    except ValueError as exc:
        raise HTTPException(409, '缓存判据无法读取') from exc
    except OSError as exc:
        raise HTTPException(503, '系统判据暂不可用，请稍后重试') from exc
    return cached if cached is not None else {'lines': {}, 'marks': {}, 'cached': False}


@router.get('/{stock_id}/evidence')
def get_evidence(stock_id: str):
    import hashlib
    with get_db() as conn:
        row = conn.execute('SELECT * FROM stocks WHERE id=?',(stock_id,)).fetchone()
    if not row:
        raise HTTPException(404,'股票不存在')
    try:
        card = json.loads(row['score_card_json']) if row['score_card_json'] else None
    except (ValueError, TypeError):
        raise HTTPException(409,'历史分析证据无法解析')
    source = (card or {}).get('input_evidence') or {}
    dataset = source.get('dataset')
    if dataset:
        encoded = json.dumps(dataset,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
        if hashlib.sha256(encoded).hexdigest() != source.get('sha256'):
            raise HTTPException(409,'冻结行情证据校验失败')
    return {'stock_id':stock_id,'end_date':row['end_date'],
            'decision':_stock_decision(row,card),'input_evidence':source or None,
            'frozen':bool(dataset)}


@router.get("")
def list_stocks(
    tag: Optional[str] = Query(None),
    exclude_tag: Optional[str] = Query(None),
    label_status: Optional[str] = Query(None),
    human_unlabeled: bool = Query(False),
    market: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    dl: Optional[str] = Query(None),
    pt: Optional[str] = Query(None),
    lk: Optional[str] = Query(None),
    sf: Optional[str] = Query(None),
    ty: Optional[str] = Query(None),
    dn: Optional[str] = Query(None),
    rating_source: Literal['effective','system','human'] = Query('effective'),
    sort_field: Literal["symbol","symbol_name","kline_end_time","created_at","end_date"] = Query("end_date"),
    sort_order: Literal["asc","desc"] = Query("desc"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=10000),
    include_candidates: bool = Query(False),
    include_test: bool = Query(False),
):
    from web.services.gt_query import filters, human_sql, grade_sql, DIMENSIONS
    criteria = dict(tag=tag, exclude_tag=exclude_tag, label_status=label_status, market=market,
                    status=status, search=search, dl=dl, pt=pt, lk=lk, sf=sf, ty=ty, dn=dn,
                    rating_source=rating_source, human_unlabeled=human_unlabeled)
    try:
        where, params = filters(**criteria)
    except ValueError as error:
        raise HTTPException(422, str(error))
    human = human_sql()
    grade_select = ', '.join(grade_sql(column) + ' AS ' + column for column in DIMENSIONS)
    separate_grades = ', '.join(grade_sql(column, source) + ' AS ' + source + '_' + column
                                for source in ('system', 'human') for column in DIMENSIONS)
    sort_expression = "CASE WHEN LENGTH(s.end_date)=10 THEN s.end_date || CASE WHEN s.market='cn' THEN ' 15:00:00' ELSE ' 16:00:00' END ELSE s.end_date END" if sort_field == 'end_date' else 's.' + sort_field
    with get_db() as conn:
        query = f"""
            SELECT s.id,s.symbol,s.symbol_name,s.market,s.end_date,s.status,
                   {grade_select},
                   {separate_grades},
                   s.conclusion AS system_conclusion,s.position_size AS system_position_size,
                   l.reason AS human_conclusion,l.verdict AS human_position_size,
                   CASE WHEN {human} THEN l.reason ELSE s.conclusion END AS conclusion,
                   CASE WHEN {human} THEN l.verdict ELSE s.position_size END AS position_size,
                   s.analyzed_at,s.created_at,s.updated_at,s.kline_end_time,
                   s.is_gt_sample,s.sample_purpose,
                   CASE WHEN {human} THEN 'labeled' ELSE 'unlabeled' END AS label_status,
                   CASE WHEN {human} THEN 'human' ELSE 'system' END AS grade_source,
                   EXISTS(SELECT 1 FROM gt_teacher_materials tm WHERE tm.stock_id=s.id) AS has_teacher_comparison
            FROM gt_rating_library s LEFT JOIN labels l ON l.stock_id=s.id
            {where} ORDER BY {sort_expression} {sort_order.upper()},s.id ASC
        """
        if include_test:
            rows = conn.execute(query, params).fetchall()
            total = len(rows)
        else:
            total = conn.execute('SELECT COUNT(*) FROM gt_rating_library s LEFT JOIN labels l ON l.stock_id=s.id ' + where, params).fetchone()[0]
            rows = conn.execute(query + ' LIMIT ? OFFSET ?', [*params,page_size,(page-1)*page_size]).fetchall()
        stock_ids = [row['id'] for row in rows]
        tags = _get_stock_tags_map(conn, stock_ids)
        reviews = {}
        review_grades = {}
        if stock_ids:
            from web.services.gt_annotation_review import REVIEW_TAGS
            placeholders = ','.join('?' for _ in stock_ids)
            active_reviews = conn.execute(f"""
                SELECT r.stock_id, t.status,
                       CASE WHEN json_valid(r.human_json) THEN r.human_json END AS human_json
                FROM gt_annotation_reviews r
                LEFT JOIN gt_annotation_review_tags t ON t.stock_id=r.stock_id
                WHERE r.stock_id IN ({placeholders})
                  AND r.id=(SELECT MAX(h.id) FROM gt_annotation_reviews h WHERE h.stock_id=r.stock_id)
                  AND r.status!='resolved'
            """, stock_ids)
            for review in active_reviews:
                stock_id, status, raw = review
                if status:
                    reviews[stock_id] = status
                    tags.setdefault(stock_id, []).append(REVIEW_TAGS[status])
                human = json.loads(raw) if raw else None
                if isinstance(human, dict) and (human.get('reason') or any(human.get(dim) for dim in DIMENSIONS)):
                    review_grades[stock_id] = {dim: human.get(dim) for dim in DIMENSIONS}
    items = [_row_to_list_item(row, tags.get(row['id'], []), reviews.get(row['id']),
                             review_grades.get(row['id'])).model_dump() for row in rows]
    if include_test:
        from web.routes.gt_holdout import library_rows
        test_items = library_rows(**criteria)
        by_id = {row['id']: row for row in rows}
        items.extend(test_items)
        items.sort(key=lambda item: item['id'])
        items.sort(key=lambda item: (by_id.get(item['id'], item)[sort_field] or ''
                                     if sort_field != 'created_at' or item['id'] in by_id
                                     else item['kline_end_time']), reverse=sort_order == 'desc')
        total = len(items)
        page = min(page, max(1, (total+page_size-1)//page_size))
        items = items[(page-1)*page_size:page*page_size]
    return {'items': items, 'total': total, 'page': page, 'page_size': page_size,
            'total_pages': max(1,(total+page_size-1)//page_size)}


@router.get("/progress", response_model=AnalysisProgress)
def get_analysis_progress():
    p = get_progress()
    return AnalysisProgress(**p)


@router.post("/import", response_model=ImportResult)
def import_stocks(req: StockImport):
    from core import detect_market
    symbols = [s.strip() for s in req.symbols if s.strip()]
    if not symbols:
        raise HTTPException(400, "股票列表不能为空")
    if not req.end_date:
        raise HTTPException(400, "标注导入必须指定截止日期 end_date")

    now = datetime.now().isoformat()
    imported = 0
    skipped = 0
    new_stock_ids = []

    with get_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        # 确保 tags 存在
        tag_ids = []
        if req.tags:
            for tag_name in req.tags:
                tag_name = tag_name.strip()
                if not tag_name:
                    continue
                row = conn.execute("SELECT id FROM tags WHERE name=?", (tag_name,)).fetchone()
                if row:
                    tag_ids.append(row['id'])
                else:
                    tag_id = str(uuid.uuid4())
                    conn.execute(
                        "INSERT INTO tags (id, name, created_at) VALUES (?,?,?)",
                        (tag_id, tag_name, now)
                    )
                    tag_ids.append(tag_id)

        for sym in symbols:
            market = detect_market(sym)
            existing = conn.execute(
                "SELECT id FROM stocks WHERE symbol=? AND market=? AND COALESCE(end_date, '')=COALESCE(?, '') AND gt_source_key IS NULL",
                (sym, market, req.end_date)
            ).fetchone()
            if existing:
                skipped += 1
                stock_id = existing['id']
            else:
                stock_id = str(uuid.uuid4())
                conn.execute(
                    "INSERT INTO stocks (id, symbol, market, end_date, created_at,is_gt_sample) VALUES (?,?,?,?,?,1)",
                    (stock_id, sym, market, req.end_date, now)
                )
                imported += 1
                new_stock_ids.append(stock_id)

            # 关联 tags
            for tid in tag_ids:
                existing_link = conn.execute(
                    "SELECT 1 FROM stock_tags WHERE stock_id=? AND tag_id=?",
                    (stock_id, tid)
                ).fetchone()
                if not existing_link:
                    conn.execute(
                        "INSERT INTO stock_tags (stock_id, tag_id) VALUES (?,?)",
                        (stock_id, tid)
                    )

    return ImportResult(imported=imported, skipped=skipped, stock_ids=new_stock_ids)


def _submit_analysis(stock_ids):
    try:
        ids=list(dict.fromkeys(stock_ids))
        if not ids:raise ValueError('没有待分析的股票')
        with get_db() as conn:
            rows=conn.execute('SELECT id,end_date,monitoring_state FROM stocks WHERE id IN ('+','.join('?' for _ in ids)+')',ids).fetchall()
        if len(rows)!=len(ids):raise LookupError('部分股票不存在')
        instruments=[r for r in rows if r['end_date'] is None and r['monitoring_state'] is not None]
        if instruments:
            if len(instruments)!=len(rows):raise ValueError('品种扫描与历史研究请分别提交')
            if any(r['monitoring_state']!='enabled' for r in instruments):raise TaskConflict('品种已停用，无法扫描')
            from web.services.two_layer_scan import prepare_attention
            return prepare_attention(ids)
        # Explicit historical/non-member research does not enter daily coverage,
        # focus, or the scan notification pipeline.
        return get_task_manager().submit(stock_ids)
    except TaskConflict as exc:
        raise HTTPException(409,str(exc))
    except QueueFull as exc:
        raise HTTPException(429,str(exc))
    except LookupError as exc:
        raise HTTPException(404,str(exc))
    except ValueError as exc:
        raise HTTPException(400,str(exc))


@router.get('/tasks')
def analysis_task_history(limit: int = Query(50,ge=1,le=200)):
    return get_task_manager().history(limit)


@router.post('/analyze',status_code=202)
def trigger_batch_analyze(req: dict = None):
    if not req:
        raise HTTPException(400,'请指定 stock_ids 或 tag')
    stock_ids = req.get('stock_ids')
    if stock_ids is not None and (not isinstance(stock_ids,list) or any(not isinstance(s,str) for s in stock_ids)):
        raise HTTPException(422,'stock_ids 必须为字符串列表')
    if not stock_ids and req.get('tag'):
        with get_db() as conn:
            rows = conn.execute("SELECT st.stock_id FROM stock_tags st JOIN tags t ON t.id=st.tag_id WHERE t.name=?",(req['tag'],)).fetchall()
            stock_ids = [r['stock_id'] for r in rows]
    if not stock_ids:
        raise HTTPException(400,'没有找到待分析的股票')
    batch = _submit_analysis(stock_ids)
    return {'message':f'已提交 {batch["total"]} 个分析任务',**batch}


@router.post('/{stock_id}/analyze',status_code=202)
def trigger_single_analyze(stock_id: str):
    batch = _submit_analysis([stock_id])
    return {'message':'分析任务已提交',**batch}


@router.post('/{stock_id}/stop-analyze')
def stop_single_analyze(stock_id: str):
    with get_db() as conn:
        if not conn.execute('SELECT 1 FROM stocks WHERE id=?',(stock_id,)).fetchone():
            raise HTTPException(404,'股票不存在')
    stopped = bool(get_task_manager().cancel(stock_id))
    return {'message':'分析已取消' if stopped else '当前没有分析任务','stopped':stopped}


@router.post("/batch-update")
def batch_update_stocks(req: BatchUpdate):
    if not req.stock_ids:
        raise HTTPException(400, "stock_ids 不能为空")

    with get_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        # 验证所有 stock_id 存在
        placeholders = ','.join('?' * len(req.stock_ids))
        existing = conn.execute(
            f"SELECT * FROM stocks WHERE id IN ({placeholders})", req.stock_ids
        ).fetchall()
        existing_ids = {r['id'] for r in existing}
        missing = [sid for sid in req.stock_ids if sid not in existing_ids]
        if missing:
            raise HTTPException(404, f"股票不存在: {', '.join(missing[:3])}")

        now = datetime.now().isoformat()

        # 批量更新 end_date
        if req.end_date is not None:
            changed = [row for row in existing if row['end_date'] != req.end_date]
            for row in changed:
                _require_cutoff_editable(row)
            if changed:
                ids = [row['id'] for row in changed]
                _invalidate_analysis_tasks(conn,ids)
                marks = ','.join('?' for _ in ids)
                conn.execute(
                    f"UPDATE stocks SET end_date=?, status='pending',analysis_task_id=NULL,error_message=NULL,score_card_json=NULL,chart_path=NULL,dl_grade=NULL,pt_grade=NULL,lk_grade=NULL,sf_grade=NULL,ty_grade=NULL,dn_grade=NULL,conclusion=NULL,position_size=NULL,analyzed_at=NULL,kline_end_time=NULL WHERE id IN ({marks})",
                    [req.end_date] + ids)

        # 批量更新 tags
        if req.tags is not None:
            # 确保 tags 存在
            tag_ids = []
            for tag_name in req.tags:
                tag_name = tag_name.strip()
                if not tag_name:
                    continue
                tag_row = conn.execute("SELECT id FROM tags WHERE name=?", (tag_name,)).fetchone()
                if tag_row:
                    tag_ids.append(tag_row['id'])
                else:
                    tag_id = str(uuid.uuid4())
                    conn.execute(
                        "INSERT INTO tags (id, name, created_at) VALUES (?,?,?)",
                        (tag_id, tag_name, now)
                    )
                    tag_ids.append(tag_id)

            for stock_id in req.stock_ids:
                if req.tag_mode == "replace":
                    conn.execute("DELETE FROM stock_tags WHERE stock_id=?", (stock_id,))

                for tid in tag_ids:
                    existing_link = conn.execute(
                        "SELECT 1 FROM stock_tags WHERE stock_id=? AND tag_id=?",
                        (stock_id, tid)
                    ).fetchone()
                    if not existing_link:
                        conn.execute(
                            "INSERT INTO stock_tags (stock_id, tag_id) VALUES (?,?)",
                            (stock_id, tid)
                        )

    return {"message": f"已更新 {len(req.stock_ids)} 只股票"}


@router.get("/{stock_id}", response_model=StockDetail)
def get_stock(stock_id: str, include_teacher: bool = True):
    with get_db() as conn:
        row = conn.execute("SELECT * FROM stocks WHERE id=?", (stock_id,)).fetchone()
        if not row:
            raise HTTPException(404, "股票不存在")

        rating = conn.execute('SELECT * FROM gt_rating_library WHERE id=?', (stock_id,)).fetchone() if row['is_gt_sample'] else None
        label_row = conn.execute(
            "SELECT * FROM labels WHERE stock_id=?", (stock_id,)
        ).fetchone()
        group = conn.execute('SELECT note FROM gt_group_notes WHERE stock_id=?', (stock_id,)).fetchone()

        # 获取 tags
        tag_rows = conn.execute("""
            SELECT t.name FROM tags t
            JOIN stock_tags st ON st.tag_id = t.id
            WHERE st.stock_id = ?
        """, (stock_id,)).fetchall()
        tags = [t['name'] for t in tag_rows]

    score_card = None
    if row['score_card_json']:
        try:
            score_card = json.loads(row['score_card_json'])
        except (json.JSONDecodeError, TypeError):
            pass

    fundamentals = None
    if row['fundamental_json']:
        try:
            fundamentals = json.loads(row['fundamental_json'])
        except (json.JSONDecodeError, TypeError):
            pass

    label = None
    if label_row:
        label = {
            'dl_grade': label_row['dl_grade'],
            'dl_note': label_row['dl_note'],
            'pt_grade': label_row['pt_grade'],
            'pt_note': label_row['pt_note'],
            'lk_grade': label_row['lk_grade'],
            'lk_note': label_row['lk_note'],
            'sf_grade': label_row['sf_grade'],
            'sf_note': label_row['sf_note'],
            'ty_grade': label_row['ty_grade'],
            'ty_note': label_row['ty_note'],
            'dn_grade': label_row['dn_grade'],
            'dn_note': label_row['dn_note'],
            'verdict': label_row['verdict'],
            'reason': label_row['reason'],
        }

    from web.services.gt_query import has_human, DIMENSIONS
    is_gt = bool(row['is_gt_sample'])
    human = is_gt and has_human(label_row)
    system = rating if is_gt else row
    effective = {dimension: (label_row[dimension] or None) if human else system[dimension]
                 for dimension in DIMENSIONS}
    eff_dl, eff_pt, eff_lk, eff_sf, eff_ty, eff_dn = [effective[dimension] for dimension in DIMENSIONS]
    eff_position_size = label_row['verdict'] if human else system['position_size']
    eff_conclusion = label_row['reason'] if human else system['conclusion']
    teacher = None
    if include_teacher:
        from web.services.gt_samples import teacher_comparison
        try:
            teacher = teacher_comparison(stock_id)
        except (ValueError, OSError, KeyError, TypeError) as error:
            raise HTTPException(409, '老师对照资料验证失败：' + str(error))
    from web.services.gt_replay import replay_availability
    replay_available, replay_reason = replay_availability(dict(row))
    from web.services.gt_inputs import preparation_availability
    reanalysis_available, reanalysis_reason = (True, None) if replay_available else preparation_availability(dict(row))
    from web.services.gt_context import load as load_gt_context, load_quality_scope
    context_review = load_gt_context(stock_id) if is_gt else None
    if context_review:
        context_review = {**context_review, 'quality_scope': load_quality_scope(stock_id, label_row, context_review, score_card)}

    return StockDetail(
        id=row['id'],
        symbol=row['symbol'],
        symbol_name=row['symbol_name'],
        market=row['market'],
        end_date=row['end_date'],
        status=row['status'],
        analysis_task_id=row['analysis_task_id'],
        monitoring_state=row['monitoring_state'],
        error_message=row['error_message'],
        score_card=(json.loads(rating['score_card_json']) if rating['score_card_json'] else None) if is_gt else score_card,
        decision=None if is_gt else _stock_decision(row,score_card),
        dl_grade=eff_dl,
        pt_grade=eff_pt,
        lk_grade=eff_lk,
        sf_grade=eff_sf,
        ty_grade=eff_ty,
        dn_grade=eff_dn,
        conclusion=eff_conclusion,
        position_size=eff_position_size,
        label=label,
        group_note=group['note'] if group else '',
        analyzed_at=row['analyzed_at'],
        updated_at=row['updated_at'] if 'updated_at' in row.keys() else None,
        kline_end_time=row['kline_end_time'] if 'kline_end_time' in row.keys() else None,
        tags=tags,
        fundamentals=fundamentals,
        is_gt_sample=is_gt, sample_purpose=row['sample_purpose'],
        grade_source='human' if human else 'system',
        label_status='labeled' if human else 'unlabeled',
        teacher_comparison=teacher, gt_context_review=context_review, frozen_replay_available=replay_available,
        replay_unavailable_reason=reanalysis_reason, reanalysis_available=reanalysis_available,
    )


@router.put('/{stock_id}/market-time')
def update_market_time(stock_id: str, req: StockUpdate):
    if not req.end_date:
        raise HTTPException(400, '请选择行情时间')
    from web.services.market_time import change_market_time
    try:
        return change_market_time(stock_id, req.end_date)
    except LookupError as exc:
        raise HTTPException(404, str(exc))
    except (ValueError, OSError) as exc:
        raise HTTPException(400, str(exc))


@router.put("/{stock_id}")
def update_stock(stock_id: str, req: StockUpdate):
    with get_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT * FROM stocks WHERE id=?", (stock_id,)).fetchone()
        if not row:
            raise HTTPException(404, "股票不存在")

        if req.end_date is not None and req.end_date != row['end_date']:
            _require_cutoff_editable(row)
            _invalidate_analysis_tasks(conn,[stock_id])
            conn.execute("UPDATE stocks SET end_date=?, updated_at=?, status='pending',analysis_task_id=NULL,error_message=NULL,score_card_json=NULL,chart_path=NULL,dl_grade=NULL,pt_grade=NULL,lk_grade=NULL,sf_grade=NULL,ty_grade=NULL,dn_grade=NULL,conclusion=NULL,position_size=NULL,analyzed_at=NULL,kline_end_time=NULL WHERE id=?",
                         (req.end_date, datetime.now().isoformat(), stock_id))

        if req.tags is not None:
            # 替换式更新 tags
            conn.execute("DELETE FROM stock_tags WHERE stock_id=?", (stock_id,))
            now = datetime.now().isoformat()
            for tag_name in req.tags:
                tag_name = tag_name.strip()
                if not tag_name:
                    continue
                tag_row = conn.execute("SELECT id FROM tags WHERE name=?", (tag_name,)).fetchone()
                if tag_row:
                    tag_id = tag_row['id']
                else:
                    tag_id = str(uuid.uuid4())
                    conn.execute(
                        "INSERT INTO tags (id, name, created_at) VALUES (?,?,?)",
                        (tag_id, tag_name, now)
                    )
                conn.execute(
                    "INSERT INTO stock_tags (stock_id, tag_id) VALUES (?,?)",
                    (stock_id, tag_id)
                )
            # 更新 updated_at
            conn.execute("UPDATE stocks SET updated_at=? WHERE id=?",
                         (datetime.now().isoformat(), stock_id))

    return {"message": "已更新"}


@router.delete("/{stock_id}")
def delete_stock(stock_id: str):
    with get_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT id FROM stocks WHERE id=?", (stock_id,)).fetchone()
        if not row:
            raise HTTPException(404, "股票不存在")
        conn.execute("DELETE FROM labels WHERE stock_id=?", (stock_id,))
        conn.execute("DELETE FROM stock_tags WHERE stock_id=?", (stock_id,))
        conn.execute("DELETE FROM stocks WHERE id=?", (stock_id,))
    return {"message": "已删除"}


@router.get("/{stock_id}/chart")
def get_chart(stock_id: str, view: Literal['rating', 'blind'] = 'rating', input_sha: Optional[str] = None):
    with get_db() as conn:
        row = conn.execute(
            "SELECT is_gt_sample,chart_path,score_card_json,symbol,symbol_name,market,kline_end_time FROM stocks WHERE id=?", (stock_id,)
        ).fetchone()
    if row and dict(row).get('is_gt_sample'):
        from web.services.gt_chart import frozen_chart
        from web.services.gt_rule_versions import read_snapshot
        try:
            snapshot = read_snapshot(config.DB_PATH, stock_id)
            return FileResponse(frozen_chart(snapshot, config.CHARTS_DIR), media_type='image/png')
        except (LookupError, ValueError, TypeError) as exc:
            raise HTTPException(409, '无法生成冻结行情裸图：' + str(exc)) from exc
    if row and (input_sha is not None or view == 'blind'):
        from web.services.analysis_chart import instrument_rating_chart, saved_instrument_chart_input
        try:
            bound = saved_instrument_chart_input(row)
            if bound is None:
                raise HTTPException(404, '当前图表没有可校验的冻结行情')
            snapshot, rating = bound
            if input_sha is not None and input_sha != snapshot['sha256']:
                raise HTTPException(409, '冻结行情已更新，请刷新详情页')
            if rating:
                chart_path = instrument_rating_chart(snapshot, rating, config.CHARTS_DIR,
                                                    annotated=view == 'rating')
                return FileResponse(chart_path, media_type='image/png', headers={'Cache-Control': 'no-cache'})
            if view == 'blind':
                from web.services.gt_chart import frozen_chart
                chart_path = frozen_chart(snapshot, config.CHARTS_DIR, limit_gt_window=False)
                return FileResponse(chart_path, media_type='image/png', headers={'Cache-Control': 'no-cache'})
        except (ValueError, KeyError, TypeError) as exc:
            raise HTTPException(409, '无法生成冻结行情图表：' + str(exc)) from exc
    if not row or not row['chart_path']:
        raise HTTPException(404, "图表不存在")

    chart_path = Path(row['chart_path'])
    if not chart_path.resolve().is_relative_to(config.CHARTS_DIR.resolve()):
        raise HTTPException(404,'图表不在当前图表目录中')
    if not chart_path.is_file():
        raise HTTPException(404, "图表文件不存在")

    from web.services.analysis_chart import saved_analysis_chart
    try:
        chart_path = saved_analysis_chart(dict(row), config.CHARTS_DIR)
    except (ValueError, KeyError, TypeError, StopIteration) as exc:
        raise HTTPException(409, "历史图表标注恢复失败：" + str(exc)) from exc
    return FileResponse(str(chart_path), media_type="image/png")


def _get_stock_tags_map(conn, stock_ids: list) -> dict:
    """批量获取股票的 tags，返回 {stock_id: [tag_name, ...]}"""
    if not stock_ids:
        return {}
    placeholders = ','.join('?' * len(stock_ids))
    rows = conn.execute(f"""
        SELECT st.stock_id, t.name
        FROM stock_tags st
        JOIN tags t ON t.id = st.tag_id
        WHERE st.stock_id IN ({placeholders})
    """, stock_ids).fetchall()

    result = {}
    for r in rows:
        result.setdefault(r['stock_id'], []).append(r['name'])
    return result


def _row_to_list_item(row, tags: list, review_status: str | None, human_review: dict | None) -> StockListItem:
    from web.services.gt_query import DIMENSIONS
    def evaluation(source):
        return {**{column: row[source + '_' + column] for column in DIMENSIONS},
                'position_size': row[source + '_position_size'],
                'conclusion': row[source + '_conclusion']}
    return StockListItem(
        id=row['id'],
        symbol=row['symbol'],
        symbol_name=row['symbol_name'],
        market=row['market'],
        end_date=row['end_date'],
        status=row['status'],
        dl_grade=row['dl_grade'],
        pt_grade=row['pt_grade'],
        lk_grade=row['lk_grade'],
        sf_grade=row['sf_grade'],
        ty_grade=row['ty_grade'],
        dn_grade=row['dn_grade'],
        conclusion=row['conclusion'],
        position_size=row['position_size'],
        label_status=row['label_status'],
        review_status=review_status,
        analyzed_at=row['analyzed_at'],
        updated_at=row['updated_at'] if 'updated_at' in row.keys() else None,
        kline_end_time=row['kline_end_time'] if 'kline_end_time' in row.keys() else None,
        tags=tags,
        is_gt_sample=bool(row['is_gt_sample']),
        sample_purpose=row['sample_purpose'],
        grade_source=row['grade_source'],
        has_teacher_comparison=bool(row['has_teacher_comparison']),
        system_judgment=evaluation('system'),
        human_gt=evaluation('human') if row['label_status']=='labeled' else None,
        human_review=human_review,
    )


def _require_cutoff_editable(row):
    if row['is_gt_sample']:
        try:
            frozen = (json.loads(row['score_card_json'] or '{}').get('input_evidence') or {}).get('dataset')
        except (ValueError, TypeError, AttributeError):
            raise HTTPException(409, '样本冻结资料无法解析，请先核查原始记录')
        if frozen:
            raise HTTPException(409, '该GT样本已冻结行情；如需不同截止时间，请另建样本')


def _invalidate_analysis_tasks(conn,stock_ids):
    placeholders = ','.join('?' for _ in stock_ids)
    conn.execute(f"UPDATE analysis_tasks SET state='cancelled',finished_at=?,error_message='截止日期已修改' WHERE stock_id IN ({placeholders}) AND state IN ('queued','running')",[datetime.now().isoformat(),*stock_ids])
