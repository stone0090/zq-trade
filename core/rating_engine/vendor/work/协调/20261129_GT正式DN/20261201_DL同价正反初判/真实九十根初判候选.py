"""Independently measure K90 membership and rerate the unchanged frozen entry."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
import sys

import joblib
import numpy as np

from 同价配对的九十根初判 import HERE,arithmetic,corpus,external,feature,method,read,sources_with_fixed_reference

for part in ('外沿共用','双边复核'):
    sys.path.insert(0,str(HERE.parent/('20261201_DL'+part)))
import 旧支撑冻结补证复算 as upstream
from 双边接续放行 import apply as promote

BASE=upstream.BASE
SAVE=upstream.store
LOCK=HERE/'真实九十根初判冻结.json'
PROOF=HERE/'同价定长初判留出.json'
FIT=HERE/'真实九十根两头模型.joblib'
READY=HERE/'真实九十根全量拟合预检.json'
THRESHOLD=.90


def want(a,b,old):
    if min(a,b)>=THRESHOLD and old=='C':
        return 'S'
    if max(a,b)<=1-THRESHOLD and old=='S':
        return 'C'
    return None


def fit():
    evidence=read(PROOF)
    trials=[r for r in evidence['rows'] if r['arm']=='direct']
    assert not [r for r in trials if r['role']=='development' and want(*r['heads'],r['prior'])]
    actual,_,_=corpus()
    f=[r for r in actual if r['role']=='development']
    assert len(f)==185
    x=np.stack([r['X'] for r in f])
    y=np.asarray([r['y'] for r in f])
    weight=Counter(r['group'] for r in f)
    w=np.asarray([1/weight[r['group']] for r in f])
    models=[method(k).fit(x,y,sample_weight=w) for k in ('extra-trees','hist')]
    assert not FIT.exists()
    joblib.dump(models,FIT)
    records=[]
    for r in actual:
        q=[float(cls.predict_proba([r['X']])[0,1]) for cls in models]
        grade=want(*q,r['prior'])
        if not grade:
            continue
        assert r['role']!='development' and r['truth']==grade
        records.append({k:r[k] for k in ('id','symbol','prior','truth','role')}|
                       dict(score=q,grade=grade))
    assert {r['grade'] for r in records}=={'S','C'}
    SAVE(READY,dict(n=len(f),trials=records))
    print([(r['symbol'],r['score'],r['grade']) for r in records],flush=True)


@lru_cache(maxsize=1)
def models():
    return joblib.load(FIT)


def spec():
    assert read(upstream.LOCK)==upstream.definitions()
    files=(Path(__file__).resolve(),HERE/'同价配对的九十根初判.py',PROOF,READY,FIT,
           upstream.LOCK,HERE.parent/'20261201_DL同入口窗'/'同入口窗口覆盖.json',
           HERE.parent/'20261201_DL起点配对'/'起点前后配对.py')
    return {str(p):sha256(p.read_bytes()).hexdigest() for p in files}


def apply(w,market,state,estimators):
    from v3_entry_events import measure_entry
    p=state['prediction']
    if p['grades']['dl'] not in ('S','C') or p['direction'] not in ('long','short'):
        return None
    at,side,sha=BASE.points(p)
    b=market['bars'][:at+1]
    e=at-int(measure_entry(b,side)['proposal_bars'])
    facts=feature(arithmetic(b,side),e)
    if facts is None:
        return None
    score=[float(clf.predict_proba([facts])[0,1]) for clf in estimators]
    grade=want(*score,p['grades']['dl'])
    if not grade:
        return None
    proof=dict(q=e-89,end=e,side=side,score=score,grade=grade)
    changed=BASE.apply(w,market,state,proof) if grade=='C' else promote(w,market,state,proof)
    result=changed['output']
    assert BASE.points(result['prediction'])==(at,side,sha) and result['prediction']['grades']['dl']==grade
    return dict(output=result,proof=proof)


def warm(chart,state):
    fit=models()
    w=upstream.clock.runtime()
    with w.deps.threadpool_limits(limits=1):
        return apply(w,chart,state,fit)


def cold(chart):
    models()
    prior=upstream.check(chart,False)
    state=prior['after']
    moved=warm(chart,state)
    return dict(before=state,after=moved['output'] if moved else state,move=moved,sha=prior['sha'])


def supplement():
    targets={a['id']:a for a in read(READY)['trials']}
    selected=[r for r in [*sources_with_fixed_reference(),*external()] if r['id'] in targets]
    with ProcessPoolExecutor(min(6,len(selected))) as pool:
        made=list(pool.map(cold,(r['chart'] for r in selected)))
    rows=[]
    totals=Counter()
    for r,m in zip(selected,made,strict=True):
        p,q=(m[k]['prediction'] for k in ('before','after'))
        same=BASE.points(p)==tuple(r['entry'])
        assert BASE.points(p)==BASE.points(q)
        before,after=(x['grades']['dl'] for x in (p,q))
        totals['n']+=1
        if same:
            totals['aligned']+=1
            totals['before']+=before==r['truth']
            totals['after']+=after==r['truth']
            if before!=after:
                totals['gain' if after==r['truth'] else 'loss']+=1
        rows.append(dict(symbol=r['chart']['symbol'],same=same,truth=r['truth'],before=before,
                         after=after,receipt=m))
    SAVE(HERE/'真实九十根补证冷算.json',dict(scores=dict(totals),rows=rows))
    print(dict(totals),[(r['symbol'],r['before'],r['after'],r['same']) for r in rows],flush=True)


def official(role):
    if role=='validation':
        data=read(HERE/'development-真实九十根验收.json')
        assert data['accepted']
        s=read(HERE/'真实九十根补证冷算.json')['scores']
        assert s.get('gain',0) and not s.get('loss',0)
    rows,state=BASE.accepted(role)
    assert not read(upstream.HERE/(role+'-同段支撑已起验收.json'))['changes']
    with ProcessPoolExecutor(6) as pool:
        output=pool.map(warm,(r['dataset'] for r in rows),(state[r['id']] for r in rows),chunksize=4)
        moved={r['id']:v for r,v in zip(rows,output,strict=True) if v}
    result=BASE.scope_score(rows,state,state|{k:v['output'] for k,v in moved.items()})
    passed=not any(v['losses'] for v in result.values())
    affected=[r for r in rows if r['id'] in moved]
    if affected:
        with ProcessPoolExecutor(min(6,len(affected))) as p:
            for r,out in zip(affected,p.map(cold,(r['dataset'] for r in affected)),strict=True):
                orig=moved[r['id']]
                assert out['sha']==r['input_sha'] and out['move']['proof']==orig['proof']
                assert all(out['after'][k]==orig['output'][k] for k in BASE.PUBLIC)
    if role=='validation':
        for v in result.values():
            v['gain_count']=len(v.pop('gains'))
            v['loss_count']=len(v.pop('losses'))
    SAVE(HERE/(role+'-真实九十根验收.json'),dict(accepted=passed,score=result,changes=len(moved)))
    x=result['all']
    print(role,len(moved),x['before']['dl_hit'],x['after']['dl_hit'],passed,flush=True)


if __name__=='__main__':
    op=sys.argv[1]
    if op=='fit':
        fit()
    elif op=='lock':
        SAVE(LOCK,spec())
    else:
        assert read(LOCK)==spec()
        if op=='supplement':
            supplement()
        else:
            assert op in ('development','validation')
            official(op)
