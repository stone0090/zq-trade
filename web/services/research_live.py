"""Opt-in isolated research backend and quotes. No brokers, models or notifications."""
import json,os,threading,uuid
from pathlib import Path
from datetime import datetime,timezone
import pandas as pd
from web import config
from web.services.research_quotes import fetch_research_bars
from web.services.plan_research import digest
_lock=threading.Lock();_run_lock=threading.Lock();_status={'enabled':False,'cycles':[]}

def require_isolated():
    if os.environ.get('ZQ_PLAN_RESEARCH_LIVE_QUOTES')!='1':raise ValueError('研究实时行情未启用')
    if config.DB_PATH==config.ROOT_DIR/'data/zqtrade.db' or os.environ.get('ZQ_PLAN_RESEARCH_ENABLED')!='1':raise ValueError('仅允许独立研究库接入行情')

class CompletedBarRuleBackend:
    name='rules-completed-bars'
    def fetch_bars(self,symbol,market,receipt_dir):
        return fetch_research_bars(symbol,market,receipt_dir=receipt_dir)
    def analyze(self,symbol,end_date=None,chart_dir=None,*,task_context=None):
        from core import detect_market
        from web.services.analysis import _rule_analyze_stock
        market=detect_market(symbol);frame,meta=self.fetch_bars(symbol,market,Path(chart_dir)/'provider_sources' if chart_dir else None)
        # The research dataset/chart use explicit completion times. Preserve provider provenance.
        spans=frame.attrs.get('bar_spans',[]);span_map={t:s for t,s in zip(frame.attrs['closed_bar_times'],spans)}
        frame.index=pd.DatetimeIndex(pd.to_datetime(frame.attrs['closed_bar_times'],utc=True)).tz_convert({'us':'America/New_York','hk':'Asia/Hong_Kong','cn':'Asia/Shanghai'}[market]).tz_localize(None)
        if end_date:frame=frame.loc[frame.index<=pd.Timestamp(end_date).tz_localize(None)]
        frame=frame.tail(300)
        result=_rule_analyze_stock(symbol,end_date,chart_dir,frame=frame);result['engine']=self.name;result['score_card']['market_data_provenance']=meta
        evidence=result['score_card']['input_evidence'];dataset=evidence['dataset']
        dataset.update(bar_time_convention='completed_bar_end_exchange_local',timezone={'us':'America/New_York','hk':'Asia/Hong_Kong','cn':'Asia/Shanghai'}[market],provider_time_label=meta.get('provider_time_label'),includes_closing_auction=meta.get('includes_closing_auction',False))
        for bar in dataset['bars']:
            bar['bar_close']=pd.Timestamp(bar['time']).tz_localize(dataset['timezone']).isoformat()
        if market=='hk':
            for bar in dataset['bars']:
                key=pd.Timestamp(bar['time']).tz_localize(dataset['timezone']).tz_convert('UTC').isoformat()
                span=next((v for k,v in span_map.items() if pd.Timestamp(k)==pd.Timestamp(key)),None)
                if span:bar.update(span)
        import hashlib
        evidence['sha256']=hashlib.sha256(json.dumps(dataset,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
        if task_context is not None:
            from web.services.scan_context import SUPPORT
            if any(task_context.get(k)!=v for k,v in SUPPORT.items()):raise ValueError('不支持该任务策略范围')
            result.update(mode=task_context['mode'],direction=task_context['direction'])
            result['score_card']['scan_task_context']=task_context
        return result

class ResearchRuleBackend(CompletedBarRuleBackend):
    name='rules-research-closed-bars'
    def analyze(self,symbol,end_date=None,chart_dir=None):
        require_isolated()
        return super().analyze(symbol,end_date,chart_dir)

def status():
    with _lock:
        result=json.loads(json.dumps(_status))
        result['autopoll_enabled']=os.environ.get('ZQ_PLAN_RESEARCH_AUTOPOLL','1')!='0' and os.environ.get('ZQ_PLAN_RESEARCH_ENABLED')=='1'
        return result

def refresh_quotes(store):
    require_isolated()
    if not _run_lock.acquire(blocking=False):return {'busy':True}
    try:
        plans=[p for p in store.get() if p['state']=='watching' and any(c['clock']=='live' for c in p['revision']['data'].get('conditions',[]))]
        quotes={};cycle={'started_at':datetime.now(timezone.utc).isoformat(),'symbols':{},'updated_plans':0,'unchanged_plans':0}
        for p in plans:
            key=(p['symbol'],p['market'])
            if key not in quotes:
                try:
                    _,meta=fetch_research_bars(*key);quotes[key]=meta;cycle['symbols']['/'.join(key)]={'ok':True,**meta}
                except Exception as e:quotes[key]={'error':str(e)};cycle['symbols']['/'.join(key)]={'ok':False,'error':str(e)}
            meta=quotes[key];current=store.get(p['id'])
            if current['state']!='watching' or current['revision']['id']!=p['revision']['id']:continue
            old=next((e for e in reversed(current['events']) if e['kind']=='quote' and e['data']['revision_id']==current['revision']['id']),None)
            if 'error' in meta:
                if old is None:continue
                q={k:old['data'][k] for k in ('price','time','bar_closed','period')};q.update(status='unknown',source='研究行情刷新失败，报价待核验')
            else:q={'price':meta['price'],'time':meta['closed_bar_end'],'bar_closed':True,'period':'1h','status':'verified','source':meta['source']+'；自动真实HTTP，未使用缓存'}
            same=old and all(old['data'].get(k)==v for k,v in q.items())
            if same:cycle['unchanged_plans']+=1;continue
            # Separate internal evidence cannot be asserted by a public/manual command.
            store.command(str(uuid.uuid4()),'quote',{'plan_id':p['id'],'expected_version':current['version'],**q},quote_evidence=meta);cycle['updated_plans']+=1
        cycle['ended_at']=datetime.now(timezone.utc).isoformat();_status['enabled']=True;_status['interval_seconds']=int(os.environ.get('ZQ_PLAN_RESEARCH_QUOTE_SECONDS','60'));_status['cycles']=(_status['cycles']+[cycle])[-20:]
        return cycle
    finally:_run_lock.release()
