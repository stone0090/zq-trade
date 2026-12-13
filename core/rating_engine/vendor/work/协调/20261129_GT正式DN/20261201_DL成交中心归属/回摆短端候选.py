"""Certify a supported short root at the actual automatic closing point."""
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
import sys

import numpy as np

from 整理端点的回摆动力 import HERE, annotated, evidence, logit_fit, score
from 成交中心的留存 import sources, read
import 试探回收入口候选 as clock

BASE=clock.BASE
LOCK=HERE/'回摆短端研究冻结.json'
MODEL=HERE/'回摆短端权重.json'
PRE=HERE/'回摆短端拟合预检.json'
CV=HERE/'整理端点回摆留出对照.json'
ACCEPT=.10


def store(path,body):
    clock.previous.save(path,body)


def fit():
    assert not MODEL.exists() and not PRE.exists()
    records=list(annotated())
    reference=[r for r in records if r['role']=='development' and r['human'] is not None]
    assert len(reference)==120
    result=logit_fit(reference,slice(None))
    n=0
    for r in read(CV)['data']:
        if r['split'] in ('symbol','market') and r['role']=='development' and r['prior']=='S':
            n+=1
            assert r['results']['dynamics'][1]>ACCEPT
    assert n>0
    eligible=[]
    for r in records:
        if r['prior']!='S':
            continue
        x,s=score(r,result)
        if s<=ACCEPT:
            assert r['truth']=='C' and x>r['q']
            eligible.append({k:r[k] for k in ('id','role','symbol','truth')}|
                            dict(start=int(x),q=r['q'],long_probability=s))
    print('model controls',n,'triggers',[(r['role'],r['symbol'],r['long_probability']) for r in eligible],
          flush=True)
    store(MODEL,dict(center=result[1].tolist(),scale=result[2].tolist(),
                     coefficients=result[3].tolist(),k=len(reference)))
    store(PRE,dict(eligible=eligible))
    assert eligible


@lru_cache(maxsize=1)
def weights():
    x=read(MODEL)
    assert x['k']==120
    return slice(None),*(np.asarray(x[k],dtype=float) for k in ('center','scale','coefficients'))


def seal():
    assert read(clock.LOCK)==clock.seal()
    protected=(Path(__file__).resolve(), HERE/'整理端点的回摆动力.py', CV, MODEL, PRE, clock.LOCK,
               HERE.parent/'20261201_DL同入口窗'/'同入口窗口覆盖.json',
               HERE.parent/'20261201_DL整理归属'/'价格复现的起点排序.py')
    return {str(p):sha256(p.read_bytes()).hexdigest() for p in protected}


def active(w,chart,state,model):
    from v3_entry_events import measure_entry
    pred=state['prediction']
    if pred['grades']['dl']!='S':
        return None
    at,side,_=BASE.points(pred)
    bars=chart['bars'][:at+1]
    end=at-int(measure_entry(bars,side)['proposal_bars'])
    observation=evidence(bars,end,side)
    if observation is None:
        return None
    grid,x,_=observation
    start,ps=score(dict(grid=grid,x=x,q=end-89),model)
    if ps>ACCEPT or start<=end-89:
        return None
    proof=dict(start=start,end=end,count=end-start+1,long_probability=ps)
    result=BASE.apply(w,chart,state,proof)
    assert BASE.points(result['output']['prediction'])==BASE.points(pred)
    assert result['output']['prediction']['grades']['dl']=='C'
    result['output']['basis']['dl_reason']='近期独立整理的回摆与旧段的成交行为不同，当前可确认的起点至右端不足90根。'
    return result


def warm(market,pred):
    model=weights()
    w=clock.runtime()
    with w.deps.threadpool_limits(limits=1):
        return active(w,market,pred,model)


def cold(chart):
    model=weights()
    prior=clock.cold(chart)
    w=clock.runtime()
    with w.deps.threadpool_limits(limits=1):
        move=active(w,chart,prior['after'],model)
    return dict(before=prior['after'],after=move['output'] if move else prior['after'],
                change=move,sha=prior['sha'])


def supplement():
    picked={x['id'] for x in read(PRE)['eligible'] if x['role']!='development'}
    rows=[r for r in sources() if r['id'] in picked]
    assert rows
    with ProcessPoolExecutor(min(len(rows),6)) as pool:
        replies=list(pool.map(cold,(r['chart'] for r in rows)))
    counts={'gain':0,'loss':0}
    for r,reply in zip(rows,replies,strict=True):
        a,b=(reply[k]['prediction'] for k in ('before','after'))
        goal=(r['entry'],r['truth'])
        assert (BASE.points(b),b['grades']['dl'])==goal
        if reply['change']:
            assert a['grades']['dl']=='S'
            counts['gain']+=1
    store(HERE/'回摆短端补证冷算.json',dict(counts=counts,receipts=replies))
    print(counts,flush=True)


def official(role):
    if role=='validation':
        assert read(HERE/'development-回摆短端验收.json')['passed']
        assert read(HERE/'回摆短端补证冷算.json')['counts']['gain']>0
    rows,state=BASE.accepted(role)
    assert not read(clock.HERE/(role+'-试探回收验收.json'))['changes']
    delta={}
    with ProcessPoolExecutor(6) as pool:
        output=pool.map(warm,(r['dataset'] for r in rows),(state[r['id']] for r in rows),chunksize=4)
        delta={r['id']:z for r,z in zip(rows,output,strict=True) if z}
    result=BASE.scope_score(rows,state,state|{k:v['output'] for k,v in delta.items()})
    selected=[r for r in rows if r['id'] in delta]
    if selected:
        with ProcessPoolExecutor(min(len(selected),6)) as pool:
            fresh=pool.map(cold,(r['dataset'] for r in selected))
            for r,response in zip(selected,fresh,strict=True):
                assert response['sha']==r['input_sha']
                expected=delta[r['id']]
                assert all(response['after'][k]==expected['output'][k] for k in BASE.PUBLIC)
                assert response['change']['proof']==expected['proof']
    passed=not any(v['losses'] for v in result.values())
    if role=='validation':
        for v in result.values():
            v['loss_count']=len(v.pop('losses'))
            v['gain_count']=len(v.pop('gains'))
    store(HERE/(role+'-回摆短端验收.json'),dict(passed=passed,changes=len(delta),score=result))
    x=result['all']
    print(role,'changes',len(delta),'strict',x['before']['dl_hit'],x['after']['dl_hit'],passed,flush=True)


if __name__=='__main__':
    mode=sys.argv[1]
    if mode=='fit':
        fit()
    elif mode=='lock':
        store(LOCK,seal())
    else:
        assert read(LOCK)==seal()
        if mode=='supplement':
            supplement()
        else:
            assert mode in ('development','validation')
            official(mode)
