"""When the whole paid range changes at a real gap, count the new shelf."""
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import sys

from 缺口与实体价层 import HERE,witness
from 重复低沿与有效上沿 import PRIOR
from 本轮基线 import BASE,FOLLOW,extra,metrics,points,read
from 跳空前未重建收线 import current
from 回访保留独立释放 import preserve
from 同段首破收线 import LOCK as PRIOR_LOCK

LOCK=HERE/'新成交层门禁冻结.json'
PROOF=HERE/'缺口与实体价层开发预检.json'


def seal():
    targets=(Path(__file__).resolve(),HERE/'缺口与实体价层.py',PROOF,PRIOR_LOCK,PRIOR/'研究行情入口.py',
             HERE/'接续反例人工登记.json',HERE/'接续反例采样登记.json')
    return {str(p):sha256(p.read_bytes()).hexdigest() for p in targets}


def prepare():
    source=read(PROOF)
    assert not any(k.endswith('/loss') and v for k,v in source['scores'].items())
    assert all(source['scores'].get(k,0)>0 for k in ('auxiliary/gain','recent-reviewed/gain'))
    with LOCK.open('x') as f:
        json.dump(seal(),f,ensure_ascii=False,indent=2)


def inspect(market,stage):
    from v3_entry_events import measure_entry
    p=stage['prediction']
    if p['grades']['dl']!='S':
        return None
    t,side,_=points(p)
    bars=market['bars'][:t+1]
    e=t-int(measure_entry(bars,side)['proposal_bars'])
    return witness(bars,e)


def apply(w,market,base,fact):
    from 同段换层候选 import candidate
    p=base['prediction']
    assert p['grades']['dl']=='S'
    alternative=candidate(w,market,base,fact)
    changed,subrecord=preserve(w,market,base,alternative)
    assert points(changed['prediction'])==points(p)
    assert changed['prediction']['grades']['dl']=='C'
    return dict(output=changed,proof=fact,independent=subrecord)


def dispatch(r,b,witness):
    sys.path.insert(0,str(FOLLOW))
    from 同段换层候选 import runtime
    w=runtime()
    with w.deps.threadpool_limits(limits=1):
        return apply(w,r['dataset'],b,witness)


def validate(role):
    assert read(LOCK)==seal()
    rows,old=current(role)
    active=[]
    for r in rows:
        k=r['id']
        market=r['dataset']
        base=old[k]
        obs=inspect(market,base)
        if obs:
            active.append((r,base,obs))
    new={}
    if active:
        with ProcessPoolExecutor(min(6,len(active))) as pool:
            jobs=[pool.submit(dispatch,*x) for x in active]
            for (r,_,_),job in zip(active,jobs,strict=True):
                new[r['id']]=job.result()
    values=old|{k:v['output'] for k,v in new.items()}
    before,x=metrics(rows,old)
    after,y=metrics(rows,values)
    cases=[dict(id=r['id'],symbol=r['dataset']['symbol'],before=x[r['id']],after=y[r['id']],
                group=[r['reference'].get('group'),old[r['id']]['prediction']['group'],
                       values[r['id']]['prediction']['group']])
           for r in rows if r['id'] in new]
    gains=[r['symbol'] for r in cases if not r['before']['dl'] and r['after']['dl']]
    losses=[r['symbol'] for r in cases if any(v and not r['after'][k] for k,v in r['before'].items())]
    with (HERE/(role+'-新成交层验收.json')).open('x') as f:
        json.dump(dict(before=before,after=after,gains=gains,losses=losses,changes=cases,actual=new),
                  f,ensure_ascii=False,allow_nan=False,indent=2)
    print(role,before['dl_hit'],after['dl_hit'],gains,losses,flush=True)


def cold(market,expected):
    from 研究行情入口 import replay,runtime
    w=runtime()
    with w.deps.threadpool_limits(limits=1):
        receipt=replay(w,market)
        old=receipt['updated']
        z=inspect(market,old)
        assert z==expected['proof']
        result=apply(w,market,old,z)
    print(expected['symbol'],old['prediction']['grades']['dl'],result['output']['prediction']['grades']['dl'],flush=True)
    return dict(symbol=market['symbol'],before=old['prediction'],**result)


def supplement():
    assert read(LOCK)==seal()
    roster={r['id']:r['dataset'] for r in extra()}
    for r in read(HERE/'接续反例裸图输入.json'):
        d=r['prefix']
        roster[d['sha256']]=d['dataset']
    jobs=read(PROOF)['changed']
    with ProcessPoolExecutor(min(4,len(jobs))) as pool:
        out=[pool.submit(cold,roster[r['id']],r) for r in jobs]
        results=[a.result() for a in out]
    with (HERE/'新成交层补证冷算.json').open('x') as f:
        json.dump(results,f,ensure_ascii=False,allow_nan=False,indent=2)


if __name__=='__main__':
    action=sys.argv[1]
    if action=='prepare':
        prepare()
    elif action=='supplement':
        supplement()
    else:
        validate(action)
