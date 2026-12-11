"""User-operated release review; never modifies GT or scores."""
import json
from typing import Literal
from fastapi import APIRouter,HTTPException
from fastapi.responses import FileResponse
from pathlib import Path
from pydantic import BaseModel,Field,ConfigDict,field_validator
from web.database import get_db
from web.services import release_reviews as service
from core.release_evidence import release_review

router=APIRouter(prefix='/api/stocks',tags=['release-review'])

class Interval(BaseModel):
    model_config=ConfigDict(extra='forbid')
    start_bar:int=Field(strict=True,ge=0)
    end_bar:int=Field(strict=True,ge=0)

class ReviewRequest(BaseModel):
    model_config=ConfigDict(extra='forbid')
    input_sha256:str=Field(min_length=64,max_length=64)
    event_id:str=Field(min_length=1,max_length=128)
    expected_review_id:str|None=None
    state:Literal['pending','rejected','verified','revoked']
    reviewer:str=Field(min_length=1,max_length=100)
    source_ref:str=Field(min_length=1,max_length=2000)
    note:str=Field(default='',max_length=4000)
    intervals:dict[Literal['release','adjustment','ty_at_adjustment_end','post_release_structure'],Interval|None]=Field(default_factory=dict)

    @field_validator('reviewer','source_ref')
    @classmethod
    def trimmed(cls,value):
        if not value.strip():raise ValueError('复核人与来源不能为空')
        return value.strip()

@router.get('/{stock_id}/release-review')
def get_review(stock_id:str):
    with get_db() as conn:
        row=conn.execute('SELECT * FROM stocks WHERE id=?',(stock_id,)).fetchone()
        if not row:raise HTTPException(404,'记录不存在')
        card=json.loads(row['score_card_json'] or '{}')
        source=service.frozen_source(card)
        last=service.latest(conn,stock_id)
        history=[dict(r) for r in conn.execute('''SELECT id,event_id,input_sha256,state,reviewer,source_ref,note,created_at,phase_json,chart_path
                    FROM release_reviews WHERE stock_id=? ORDER BY seq DESC LIMIT 20''',(stock_id,))]
    for item in history:
        item['phase']=json.loads(item.pop('phase_json'))
        item['chart_available']=bool(item.pop('chart_path'))
    return {'stock_id':stock_id,'event_id':service.event_id(stock_id,card),'input_evidence':source,
            'grade_sf':row['sf_grade'],'review':release_review(card,row['sf_grade']),
            'last_review_id':last['id'] if last else None,
            'last_state':last['state'] if last else None,
            'last_applies':bool(last and last['input_sha256']==source['sha256'] and last['event_id']==service.event_id(stock_id,card)),
            'history':history,'algorithm_intervals':{name:card.get(name+'_result') for name in ('dl','ty','dn')}}

@router.post('/{stock_id}/release-review')
def save_review(stock_id:str,request:ReviewRequest):
    with get_db() as conn:rid=service.save(conn,stock_id,request)
    return {'review_id':rid,'message':'复核已记录；重新分析可更新扫描结果'}

@router.get('/{stock_id}/release-review/{review_id}/evidence')
def reviewed_evidence(stock_id:str,review_id:str):
    with get_db() as conn:
        row=conn.execute('SELECT * FROM release_reviews WHERE stock_id=? AND id=?',(stock_id,review_id)).fetchone()
    if not row:raise HTTPException(404,'复核记录不存在')
    return {'review_id':review_id,'event_id':row['event_id'],'state':row['state'],
            'input_evidence':json.loads(row['input_json']),'phase':json.loads(row['phase_json']),
            'chart_url':f'/api/stocks/{stock_id}/release-review/{review_id}/chart' if row['chart_path'] else None}

def chart_response(path):
    from web import config
    if not path:raise HTTPException(404,'该次复核没有图表')
    file=Path(path).resolve()
    if not file.is_relative_to(Path(config.CHARTS_DIR).resolve()) or not file.is_file():
        raise HTTPException(404,'冻结图表不存在')
    return FileResponse(file,media_type='image/png')

@router.get('/{stock_id}/release-review-chart')
def current_review_chart(stock_id:str,input_sha256:str):
    with get_db() as conn:
        row=conn.execute('SELECT * FROM stocks WHERE id=?',(stock_id,)).fetchone()
    if not row:raise HTTPException(404,'记录不存在')
    if service.frozen_source(json.loads(row['score_card_json'] or '{}'))['sha256']!=input_sha256:
        raise HTTPException(409,'图表输入已有变化，请刷新复核窗口')
    return chart_response(row['chart_path'])

@router.get('/{stock_id}/release-review/{review_id}/chart')
def historical_review_chart(stock_id:str,review_id:str):
    with get_db() as conn:
        row=conn.execute('SELECT chart_path FROM release_reviews WHERE stock_id=? AND id=?',(stock_id,review_id)).fetchone()
    if not row:raise HTTPException(404,'复核记录不存在')
    return chart_response(row['chart_path'])
