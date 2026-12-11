"""Append-only human release reviews tied to frozen evidence, separate from GT."""
import copy
import hashlib
import json
import uuid
import shutil
from pathlib import Path
from datetime import datetime
from fastapi import HTTPException
from core.release_evidence import release_review
from core.serializer import scorecard_to_dict
from web.services.analysis_contract import AnalysisResult,DIMENSIONS


def migrate(conn):
    conn.executescript('''
    CREATE TABLE IF NOT EXISTS release_reviews (
        seq INTEGER PRIMARY KEY AUTOINCREMENT,
        id TEXT NOT NULL UNIQUE, stock_id TEXT NOT NULL,
        input_sha256 TEXT NOT NULL, event_id TEXT NOT NULL,
        state TEXT NOT NULL CHECK(state IN ('pending','rejected','verified','revoked')),
        reviewer TEXT NOT NULL, source_ref TEXT NOT NULL, note TEXT NOT NULL,
        phase_json TEXT NOT NULL, input_json TEXT NOT NULL, before_json TEXT NOT NULL,
        created_at TEXT NOT NULL
    );
    CREATE INDEX IF NOT EXISTS idx_release_review_stock ON release_reviews(stock_id,seq DESC);
    ''')
    if 'chart_path' not in {r['name'] for r in conn.execute('PRAGMA table_info(release_reviews)')}:
        conn.execute('ALTER TABLE release_reviews ADD COLUMN chart_path TEXT')


def frozen_source(card):
    source=card.get('input_evidence') or {}
    dataset=source.get('dataset') or {}
    bars=dataset.get('bars') or []
    digest=hashlib.sha256(json.dumps(dataset,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    if not bars or source.get('sha256')!=digest or any(b.get('id')!=i for i,b in enumerate(bars)):
        raise HTTPException(409,'本次冻结K线不存在或校验失败，请先重新分析')
    return source


def latest(conn,stock_id):
    return conn.execute('SELECT * FROM release_reviews WHERE stock_id=? ORDER BY seq DESC LIMIT 1',(stock_id,)).fetchone()


def event_id(stock_id,card):
    phase=card.get('release_phase_evidence') or {}
    return phase.get('reset_episode_id') or 'release-'+hashlib.sha256((stock_id+':'+frozen_source(card)['sha256']).encode()).hexdigest()[:24]


def base_result(row,card):
    return {'score_card':card,'grades':{d:row[d] for d in DIMENSIONS},'position_size':row['position_size'] or '',
            'conclusion':row['conclusion'] or '', 'market':row['market'],'last_price':row['last_price'],
            'last_data_time':row['kline_end_time'], 'engine':card.get('analysis_metadata',{}).get('engine','rules')}


def unguarded_advice(result):
    """Recover the existing rule recommendation; review never changes grades."""
    from core.types import (ScoreCard,StructureResult,PlatformResult,ContourResult,
                            ReleaseResult,SqueezeResult,MomentumResult,GradeScore,ReleaseLevel)
    from core.decision import legacy_analysis_position
    card=ScoreCard()
    types=dict(dl=StructureResult,pt=PlatformResult,lk=ContourResult,sf=ReleaseResult,ty=SqueezeResult,dn=MomentumResult)
    for dim,cls in types.items():
        grade=result['grades'].get(dim+'_grade')
        if grade not in ('S','A','B','C','1st','2nd','3rd'):
            return '等待','条件尚未确定，等待后续扫描'
        values={k:v for k,v in (result['score_card'].get(dim+'_result') or {}).items() if k in cls.__dataclass_fields__}
        values['score']=next(level for level in ReleaseLevel if str(level)==grade) if dim=='sf' else GradeScore[grade]
        values.setdefault('passed',grade!='C')
        if 'pending' in cls.__dataclass_fields__:
            values.setdefault('pending',False)
        for key in ('support_score','resistance_score'):
            if key in values: values[key]=GradeScore[values[key]] if isinstance(values[key],str) else values[key]
        setattr(card,dim+'_result',cls(**values))
    return legacy_analysis_position(card)


def recompute(result):
    result=copy.deepcopy(result)
    recommendation,reason=unguarded_advice(result)
    result['position_size']=recommendation
    result['score_card']['position_reason']=reason
    return AnalysisResult.model_validate(result).model_dump()


def apply_saved_review(conn,stock_id,result):
    """Only the latest human action can apply; revocation cannot revive an older approval."""
    row=latest(conn,stock_id)
    if not row:return result
    card=copy.deepcopy(result['score_card'])
    source=card.get('input_evidence') or {}
    if source.get('sha256')!=row['input_sha256']:
        return result  # Different input needs a new explicit review.
    saved=json.loads(row['phase_json'])
    context=card.get('release_phase_evidence') or {}
    if context.get('reset_required') and saved.get('reset_episode_id')!=context.get('reset_episode_id'):
        return result
    card['release_phase_evidence']=saved
    return recompute({**result,'score_card':card})


def save(conn,stock_id,request):
    conn.execute('BEGIN IMMEDIATE')
    row=conn.execute('SELECT * FROM stocks WHERE id=?',(stock_id,)).fetchone()
    if not row:raise HTTPException(404,'品种或标注记录不存在')
    if row['status']!='completed' or conn.execute("SELECT 1 FROM analysis_tasks WHERE stock_id=? AND state IN ('queued','running')",(stock_id,)).fetchone():
        raise HTTPException(409,'分析任务未完成，完成后再复核')
    card=json.loads(row['score_card_json'] or '{}')
    from core.decision import resolve_analysis_direction
    if resolve_analysis_direction({'score_card':card}) not in ('long','short'):
        raise HTTPException(409,'原分析方向缺失或冲突，不能通过释放复核默认补为做多')
    source=frozen_source(card)
    current=latest(conn,stock_id)
    if request.input_sha256!=source['sha256'] or request.expected_review_id!=(current['id'] if current else None):
        raise HTTPException(409,'行情或复核记录已更新，请刷新页面后再保存')
    expected_event=event_id(stock_id,card)
    if request.event_id!=expected_event:
        raise HTTPException(409,'待复核事件已更新，请刷新页面')
    current_phase=card.get('release_phase_evidence') or {}
    required=release_review(card,row['sf_grade'])['required']
    if not required and not current:
        raise HTTPException(409,'当前分析没有待复核的释放事件')
    if request.state=='revoked' and (not current or current['state']!='verified' or current['input_sha256']!=source['sha256']):
        raise HTTPException(409,'当前没有可撤回的人工核验')
    phase={k:current_phase[k] for k in ('reset_required','reset_episode_id','previous_release_data_time') if k in current_phase}
    phase.update(input_sha256=source['sha256'],review_state=request.state,review_event_id=expected_event)
    rid=str(uuid.uuid4())
    phase['review_id']=rid
    phase['human_review']={'state':request.state,'reviewer':request.reviewer,'source_ref':request.source_ref,
                           'note':request.note,'review_id':rid}
    for name,value in request.intervals.items():
        if value is None:continue
        start,end=value.start_bar,value.end_bar
        if not 0<=start<=end<len(source['dataset']['bars']):
            raise HTTPException(422,'区间边界必须按冻结K线编号填写，且起点不能大于终点')
        phase[name]=dict(start_bar=start,end_bar=end,status='verified' if request.state=='verified' else 'unverified',
                         source_ref=request.source_ref,reviewer=request.reviewer,review_id=rid)
    if phase.get('reset_required') and phase.get('release'):
        phase['release']['episode_id']=phase['reset_episode_id']
    card=copy.deepcopy(card);card['release_phase_evidence']=phase
    if request.state=='verified':
        validation=release_review(card,row['sf_grade'])
        if validation['status']!='verified':
            raise HTTPException(422,'；'.join(validation['issues']))
    result=recompute(base_result(row,card))
    chart_path=None
    if row['chart_path']:
        from web import config
        original=Path(row['chart_path']).resolve()
        directory=Path(config.CHARTS_DIR).resolve()
        if not original.is_relative_to(directory) or not original.is_file():
            raise HTTPException(409,'冻结图表不存在，请先重新分析')
        chart_path=str(directory/('release_review_'+rid+'.png'))
        shutil.copy2(original,chart_path)
    try:
        conn.execute('''INSERT INTO release_reviews(id,stock_id,input_sha256,event_id,state,reviewer,source_ref,note,
                    phase_json,input_json,before_json,created_at,chart_path) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)''',
        (rid,stock_id,source['sha256'],expected_event,request.state,request.reviewer,request.source_ref,request.note,
         json.dumps(phase,ensure_ascii=False),json.dumps(source,ensure_ascii=False),row['score_card_json'] or '{}',datetime.now().isoformat(),chart_path))
        conn.execute('UPDATE stocks SET score_card_json=?,position_size=? WHERE id=?',
                 (json.dumps(result['score_card'],ensure_ascii=False),result['position_size'],stock_id))
    except Exception:
        if chart_path:Path(chart_path).unlink(missing_ok=True)
        raise
    # Preserve scan snapshots; next reanalysis applies this review and publishes a new scan.
    from web.services.opportunities import expire
    expire(conn,stock_id,datetime.now().isoformat(),validity='review_pending_scan',strategy_mode='standard')
    return rid
