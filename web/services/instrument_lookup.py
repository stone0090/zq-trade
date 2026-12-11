"""Small, bounded metadata lookup; never schedules analysis or model work."""
import secrets
import threading
import time
from concurrent.futures import ThreadPoolExecutor
import requests
from web.database import get_db
from web.services.stock_names import meaningful_name, resolve_name

_lock=threading.Lock()
_previews={}


def query_name(symbol,market):
    """Prefer Chinese names; use a bounded public metadata fallback."""
    code=('sh' if symbol.startswith('6') else 'sz')+symbol if market=='cn' else 'rt_hk'+symbol if market=='hk' else 'gb_'+symbol.lower()
    try:
        response=requests.get('https://hq.sinajs.cn/list='+code,headers={'Referer':'https://finance.sina.com.cn'},timeout=(3,5))
        response.raise_for_status();response.encoding='gbk'
        fields=response.text.split('="',1)[-1].split(',')
        name=fields[1] if market=='hk' and len(fields)>1 else fields[0]
        name=name.strip('"; \r\n')
        if len(fields)>3 and meaningful_name(name,symbol):return name,'新浪行情'
    except (requests.RequestException,ValueError):pass
    if market=='us':
        try:
            response=requests.get('https://searchapi.eastmoney.com/api/suggest/get',
                                  params={'input':symbol,'type':14,'count':5},timeout=(3,5))
            response.raise_for_status()
            items=response.json().get('QuotationCodeTable',{}).get('Data') or []
            for item in items:
                # Suggestions also contain funds and similarly named foreign
                # listings. Only the exact ticker in a US market is eligible.
                if str(item.get('Code','')).upper()!=symbol.upper() or str(item.get('MktNum')) not in ('105','106','107'):
                    continue
                name=item.get('Name')
                if meaningful_name(name,symbol):return str(name).strip(),'东方财富品种资料'
        except (requests.RequestException,ValueError,KeyError,TypeError,AttributeError):pass
    if market!='cn':
        try:
            code=str(int(symbol))+'.HK' if market=='hk' else symbol
            response=requests.get('https://query1.finance.yahoo.com/v8/finance/chart/'+code,params={'range':'1d','interval':'1d'},timeout=(3,5))
            response.raise_for_status()
            meta=response.json()['chart']['result'][0]['meta']
            name=meta.get('longName') or meta.get('shortName')
            if meaningful_name(name,symbol):return str(name).strip(),'Yahoo行情'
        except (requests.RequestException,ValueError,KeyError,TypeError,IndexError):pass
    return '', '未查到名称，请核对代码或稍后重试'


def preview(symbols):
    from web.services.index_universe import sources
    from web.services.proxy_universe import sources as proxy_sources
    with get_db() as conn:
        existing={}
        for symbol in symbols:
            row=conn.execute('SELECT id,symbol_name,market,monitoring_state FROM stocks WHERE symbol=? AND end_date IS NULL AND is_gt_sample=0',(symbol,)).fetchone()
            if row:existing[symbol]=dict(row)
        ids=[r['id'] for r in existing.values()]
        proofs=sources(conn,ids)
        for sid,items in proxy_sources(conn,ids).items():proofs.setdefault(sid,[]).extend(items)
        stock_tags={r['id']:[t[0] for t in conn.execute('SELECT t.name FROM tags t JOIN stock_tags st ON st.tag_id=t.id WHERE st.stock_id=?',(r['id'],))] for r in existing.values()}
    def lookup(symbol):
        row=existing.get(symbol,{})
        market='cn' if symbol.isdigit() and len(symbol)==6 else 'hk' if symbol.isdigit() else 'us'
        name=row.get('symbol_name') or ''
        source='已有品种资料'
        if not meaningful_name(name,symbol):name,source=resolve_name(symbol,market)
        tags=stock_tags.get(row.get('id'),[])
        return {'symbol':symbol,'market':market,'name':name,'source':source,'verified':bool(name),'existing':row.get('monitoring_state') is not None,'tags':tags}
    with ThreadPoolExecutor(max_workers=4) as pool:items=list(pool.map(lookup,symbols))
    token=secrets.token_urlsafe(24)
    with _lock:
        now=time.monotonic()
        for key,(expiry,_) in list(_previews.items()):
            if expiry<now:_previews.pop(key,None)
        if len(_previews)>=100:_previews.pop(next(iter(_previews)))
        _previews[token]=(now+600,items)
    return {'token':token,'items':items,'can_add':all(x['verified'] for x in items)}


def confirmed(token,symbols):
    with _lock:entry=_previews.get(token)
    if not entry or entry[0]<time.monotonic():raise ValueError('查询已过期，请重新查询')
    items=entry[1]
    if [x['symbol'] for x in items]!=symbols:raise ValueError('代码已变更，请重新查询')
    if not all(x['verified'] for x in items):raise ValueError('部分代码未查到名称，请核对后重新查询')
    return {x['symbol']:x for x in items}
