"""Resolve only a supported earlier independent release followed by one continuation."""
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
from statistics import median
import sys

from 本轮基线 import BASE,FOLLOW,HERE,LAST,LOCK as BASE_LOCK,metrics,points,previous,read

LOCK=HERE/'同段首破冻结.json'


def observe(market,result):
    p=result['prediction']
    sf=result['sf_observation']
    if p['grades']['dl']!='C' or sf['sf']!='3rd' or sf['direction']!=p['direction'] or sf['bar']>=p['bar']:
        return None
    older,current=sf['bar'],p['bar']
    bars=market['bars'][:current+1]
    sign=1 if p['direction']=='long' else -1
    o=float(sign*bars[older]['Open'])
    close=float(sign*bars[older]['Close'])
    last=float(sign*bars[current]['Close'])
    if not o<close or last<=close:
        return None
    # Reuse the proved earlier independent event only while its traded
    # body remains on the release side at every later closed candle.
    afterward=[sign*c['Close'] for c in bars[older+1:]]
    if min(afterward)<=o:
        return None
    unit=median(r['High']-r['Low'] for r in bars[max(0,older-32):older])
    if unit<=0 or last-close<unit:
        return None
    return dict(prior=points(sf),continuation=points(p),release_open=o,
                release_close=close,last_close=last,range_per_bar=unit)


def apply(worker,market,result,witness):
    at,side,digest=witness['prior']
    ds=worker.deps.Context.freeze(market,at,side).dataset
    assert worker.deps.digest(ds)==digest
    older=worker.ty.sf.first_gate(ds,at,side)
    if not older or points(older)!=(at,side,digest) or older['grades']['sf']!='3rd':
        return None
    assert worker.ty.sf.qualified(older)
    sf=worker.ty.sf.rate(market,older)
    modern=worker.rate(market,sf)
    p=modern['prediction']
    assert points(p)==(at,side,digest)
    assert p['grades']['dl']=='S' and p['grades']['sf']=='3rd'
    # The previous scope can still carry real blocking evidence at the
    # freeze boundary. Reject a change that invents a live opportunity.
    if p['group']!=result['prediction']['group']:
        return None
    return modern


def compute(r,b,witness):
    sys.path.insert(0,str(FOLLOW))
    from 同段换层候选 import runtime
    w=runtime()
    with w.deps.threadpool_limits(limits=1):
        return apply(w,r['dataset'],b,witness)


def seal():
    outputs=(Path(__file__).resolve(),HERE/'本轮基线.py',BASE_LOCK,
             LAST/'候选行情入口.py',HERE/'development-同段首破验收.json')
    return {str(p):sha256(p.read_bytes()).hexdigest() for p in outputs}


def evaluate(role):
    if role=='validation':
        assert read(LOCK)==seal()
    rows,base=previous(role)
    selected=[]
    for r in rows:
        k=r['id']
        request=observe(r['dataset'],base[k])
        if request:
            selected.append((r,base[k],request))
    updates={}
    if selected:
        with ProcessPoolExecutor(min(5,len(selected))) as pool:
            work=[pool.submit(compute,*r) for r in selected]
            for (r,_,evidence),job in zip(selected,work,strict=True):
                o=job.result()
                if o:
                    updates[r['id']]=dict(output=o,evidence=evidence)
    out=base|{k:v['output'] for k,v in updates.items()}
    a,before=metrics(rows,base)
    b,after=metrics(rows,out)
    changes=[dict(id=r['id'],symbol=r['dataset']['symbol'],before=before[r['id']],after=after[r['id']],
                  groups=[r['reference'].get('group'),base[r['id']]['prediction']['group'],
                          out[r['id']]['prediction']['group']])
             for r in rows if r['id'] in updates]
    gained=[t['symbol'] for t in changes if not t['before']['dl'] and t['after']['dl']]
    lost=[t['symbol'] for t in changes if any(v and not t['after'][k] for k,v in t['before'].items())]
    report=dict(before=a,after=b,changes=changes,gains=gained,losses=lost,actual=updates)
    with (HERE/(role+'-同段首破验收.json')).open('x') as f:
        json.dump(report,f,ensure_ascii=False,allow_nan=False,indent=2)
    print(role,a['dl_hit'],b['dl_hit'],gained,lost,flush=True)
    if role=='development' and gained and not lost and b['whole']>=a['whole']:
        with LOCK.open('x') as f:
            json.dump(seal(),f,ensure_ascii=False,indent=2)


if __name__=='__main__':
    evaluate(sys.argv[1])
