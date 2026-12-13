"""Prefer the confirmed launch before a gap when intervening closes stay in its candle."""
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import sys

from 本轮基线 import BASE,FOLLOW,HERE,metrics,points,previous,read
from 同段首破收线 import LOCK as BASE_LOCK,seal as base_seal

LOCK=HERE/'跳空前未重建冻结.json'


def current(role):
    assert read(BASE_LOCK)==base_seal()
    rows,old=previous(role)
    prior=read(HERE/(role+'-同段首破验收.json'))
    now=old|{k:v['output'] for k,v in prior['actual'].items()}
    assert metrics(rows,now)[0]==prior['after']
    return rows,now


def observe(market,result):
    p=result['prediction']
    sf=result['sf_observation']
    if (p['grades']['dl']!='S' or sf['sf'] not in ('1st','2nd') or
            sf['direction']!=p['direction'] or sf['bar']>=p['bar']):
        return None
    a,z=sf['bar'],p['bar']
    sign=1 if p['direction']=='long' else -1
    left,right=('Low','High') if sign==1 else ('High','Low')
    bars=market['bars'][:z+1]
    lower,upper=sign*bars[a][left],sign*bars[a][right]
    opening,closing=sign*bars[a]['Open'],sign*bars[a]['Close']
    gap=sign*(bars[z][left]-bars[z-1][right])
    if gap<=0 or closing<=opening or a+1>=z:
        return None
    retrace=[sign*x['Close'] for x in bars[a+1:z]]
    if min(retrace)<=opening or max(retrace)>upper:
        return None
    return dict(early=points(sf),later=points(p),launch_range=[lower,upper],
                closed_spread=[min(retrace),max(retrace)],gap=gap)


def apply(w,market,result,proof):
    p=result['prediction']
    a,s,digest=proof['early']
    z,_,_=proof['later']
    ctx,_,_,layer=w.ty.engine.observations(market,z,s)
    assert w.deps.digest(ctx.dataset)==p['entry_sha']
    get=w.ty.sf.gap(market['bars'],p,layer.facts.get('selected_band'))
    if a!=get:
        return None
    prefix=w.deps.Context.freeze(market,a,s).dataset
    assert w.deps.digest(prefix)==digest
    first=w.ty.sf.natural(prefix,a,s)
    if not first or not w.ty.sf.qualified(first) or first['grades']['sf']!=result['sf_observation']['sf']:
        return None
    assert points(first)==(a,s,digest)
    stage=w.ty.sf.rate(market,first)
    output=w.rate(market,stage)
    updated=output['prediction']
    assert points(updated)==(a,s,digest)
    if updated['group']!=p['group']:
        return None
    return output


def run_case(row,prior,evidence):
    sys.path.insert(0,str(FOLLOW))
    from 同段换层候选 import runtime
    w=runtime()
    with w.deps.threadpool_limits(limits=1):
        return apply(w,row['dataset'],prior,evidence)


def stamp():
    arr=(Path(__file__).resolve(),BASE_LOCK,HERE/'development-跳空前未重建验收.json',HERE/'研究行情入口.py')
    return {str(p):sha256(p.read_bytes()).hexdigest() for p in arr}


def evaluate(role):
    if role=='validation':
        assert read(LOCK)==stamp()
    rows,old=current(role)
    active=[(r,old[r['id']],test) for r in rows if (test:=observe(r['dataset'],old[r['id']]))]
    moves={}
    if active:
        with ProcessPoolExecutor(min(5,len(active))) as p:
            work=[p.submit(run_case,*r) for r in active]
            for (r,_,test),job in zip(active,work,strict=True):
                o=job.result()
                if o is not None:
                    moves[r['id']]=dict(output=o,proof=test)
    before,left=metrics(rows,old)
    output=old|{k:r['output'] for k,r in moves.items()}
    after,right=metrics(rows,output)
    changed=[dict(id=r['id'],symbol=r['dataset']['symbol'],before=left[r['id']],after=right[r['id']],
                  groups=[r['reference'].get('group'),old[r['id']]['prediction']['group'],
                          output[r['id']]['prediction']['group']])
             for r in rows if r['id'] in moves]
    gain=[x['symbol'] for x in changed if not x['before']['dl'] and x['after']['dl']]
    loss=[x['symbol'] for x in changed if any(v and not x['after'][k] for k,v in x['before'].items())]
    with (HERE/(role+'-跳空前未重建验收.json')).open('x') as f:
        json.dump(dict(before=before,after=after,gain=gain,loss=loss,changed=changed,actual=moves,
                       examined=[r['dataset']['symbol'] for r,_,_ in active]),
                  f,ensure_ascii=False,allow_nan=False,indent=2)
    print(role,before['dl_hit'],after['dl_hit'],'gain',gain,'loss',loss,'trigger',len(active),flush=True)
    if role=='development' and gain and not loss and after['whole']>=before['whole']:
        with LOCK.open('x') as f:
            json.dump(stamp(),f,ensure_ascii=False,indent=2)


if __name__=='__main__':
    evaluate(sys.argv[1])
