"""Local manual intent annotation endpoints; never produce trading notifications."""
import json,sqlite3
from fastapi import APIRouter,Depends,HTTPException,Request
from fastapi.responses import Response
from fastapi.templating import Jinja2Templates
from web import config
from web.database import get_connection
from web.services import intent_research as service
from core.intent.contracts import (CreateCase,Event,Review,Evaluate,Proposal,BarProfileCommand,ProfileSampleCommand,
    StockTradeImport,ProfileEvidence,ProfileAudit,PriceAnchors)
from web.services import stock_profiles

router=APIRouter()

def connection():
    if not config.INTENT_RESEARCH_ENABLED:raise HTTPException(404,'意图标注研究未启用')
    # FastAPI may resume dependency cleanup on a different worker. Each request
    # owns this connection; endpoint and cleanup access it sequentially.
    c=sqlite3.connect(str(config.DB_PATH),timeout=15,check_same_thread=False)
    c.row_factory=sqlite3.Row
    c.execute("PRAGMA busy_timeout=15000")
    c.execute("PRAGMA foreign_keys=ON")
    try:
        service.migrate(c)
        yield c
        c.commit()
    except Exception:
        c.rollback();raise
    finally:c.close()

@router.get('/research/intent')
def page(request:Request,c=Depends(connection)):
    return Jinja2Templates(directory=str(config.ROOT_DIR/'web/templates')).TemplateResponse(request=request,name='intent_research.html',context={'active_page':'stocks'})

@router.get('/research/profile-samples')
def sample_page(request:Request,c=Depends(connection)):
    return Jinja2Templates(directory=str(config.ROOT_DIR/'web/templates')).TemplateResponse(request=request,name='profile_samples.html',context={'active_page':'stocks'})

@router.post('/api/research/intent/profile-samples')
def sample(req:ProfileSampleCommand,c=Depends(connection)):return service.public_profile_sample(c,req)

@router.get('/api/research/intent/profile-samples')
def sample_list(c=Depends(connection)):
    return [dict(r) for r in c.execute('SELECT id,request_json,created_at FROM intent_profile_samples ORDER BY created_at DESC')]

@router.get('/api/research/intent/profile-samples/{sid}')
def sample_get(sid:str,c=Depends(connection)):
    return service.get_public_profile_sample(c,sid)

@router.get('/api/research/intent/schema')
def schema(c=Depends(connection)):
    from core.intent.policy import branch_contracts
    return branch_contracts()

@router.get('/api/research/intent/origin')
def origin(kind:str,record_id:str,c=Depends(connection)):
    if kind not in ('instrument','annotation','opportunity'):raise HTTPException(422,'来源类型无效')
    evidence,_=service.capture(c,kind,record_id)
    return {'input_sha256':evidence['sha256'],'dataset':evidence['dataset']}

@router.get('/api/research/intent/cases')
def listing(c=Depends(connection)):
    return [dict(r) for r in c.execute('SELECT id,symbol,market,cutoff,created_at,config_json FROM intent_cases ORDER BY cutoff DESC,created_at DESC')]

@router.post('/api/research/intent/cases')
def create(req:CreateCase,c=Depends(connection)):return service.create(c,req)

@router.get('/api/research/intent/cases/{cid}')
def get(cid:str,c=Depends(connection)):return service.view(c,cid)

@router.post('/api/research/intent/cases/{cid}/events')
def event(cid:str,req:Event,c=Depends(connection)):return service.event(c,cid,req)

@router.post('/api/research/intent/cases/{cid}/reviews')
def review(cid:str,req:Review,c=Depends(connection)):return service.review(c,cid,req)

@router.post('/api/research/intent/cases/{cid}/evaluate')
def evaluate(cid:str,req:Evaluate,c=Depends(connection)):return service.evaluate(c,cid,req)

@router.post('/api/research/intent/cases/{cid}/proposals')
def proposal(cid:str,req:Proposal,c=Depends(connection)):return service.proposal(c,cid,req)

@router.post('/api/research/intent/cases/{cid}/profiles')
def profile(cid:str,req:BarProfileCommand,c=Depends(connection)):return service.bar_distribution(c,cid,req)

@router.post('/api/research/intent/cases/{cid}/trade-imports')
def trade_import(cid:str,req:StockTradeImport,c=Depends(connection)):return stock_profiles.import_trades(c,cid,req)

@router.post('/api/research/intent/cases/{cid}/profile-evidence')
def profile_evidence(cid:str,req:ProfileEvidence,c=Depends(connection)):return stock_profiles.evidence(c,cid,req)

@router.post('/api/research/intent/cases/{cid}/profile-audits')
def profile_audit(cid:str,req:ProfileAudit,c=Depends(connection)):return stock_profiles.audit(c,cid,req)

@router.post('/api/research/intent/cases/{cid}/price-anchors')
def price_anchors(cid:str,req:PriceAnchors,c=Depends(connection)):return stock_profiles.anchors(c,cid,req)

@router.get('/api/research/intent/cases/{cid}/trade-inputs/{pid}')
def raw_trade_input(cid:str,pid:str,c=Depends(connection)):
    case=service.view(c,cid)
    if pid not in {p['id'] for p in case['profiles']}:raise HTTPException(404,'逐笔版本不属于此标注')
    profile=next(p for p in case['profiles'] if p['id']==pid)
    row=stock_profiles.raw_input(c,profile)
    return Response(row['raw_csv'],media_type='text/csv',headers={'Content-Disposition':f'attachment; filename="trades-{pid}.csv"','Cache-Control':'no-store'})

@router.get('/api/research/intent/cases/{cid}/chart')
def chart(cid:str,c=Depends(connection)):
    r=service.get_case(c,cid)
    return Response(r['chart_svg'],media_type='image/svg+xml',headers={'Cache-Control':'no-store','Content-Security-Policy':"default-src 'none'; style-src 'unsafe-inline'; sandbox"})

@router.get('/api/research/intent/cases/{cid}/original-chart')
def original(cid:str,c=Depends(connection)):
    return Response(service.get_case(c,cid)['original_png'],media_type='image/png',headers={'Cache-Control':'no-store'})

@router.get('/api/research/intent/cases/{cid}/export')
def export(cid:str,c=Depends(connection)):
    data=service.view(c,cid)
    data['blind_test_eligible']=False
    data['export_scope']='开发研究证据；原始PNG可能包含所选截止后的来源走势，不用于盲测'
    return Response(json.dumps(data,ensure_ascii=False,indent=2),media_type='application/json',headers={'Content-Disposition':f'attachment; filename="intent-{cid}.json"'})
