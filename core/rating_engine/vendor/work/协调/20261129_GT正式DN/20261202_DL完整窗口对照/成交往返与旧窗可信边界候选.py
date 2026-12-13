"""Apply a calibrated short diagnosis only when the start of the current area is unproved."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from multiprocessing import get_context
from pathlib import Path
import sys

import joblib
import numpy as np

from 本轮已验DL基线 import BASE, accepted, automatic, receipt
from 同向已释放短窗上界候选 import upstream,regrade
from 成交价位往返路径 import records,descriptors,regime_features,train
from 九十根前已成交新段保护 import established
from 往返特征分来源评分边界 import by_scope,GROUP
from 新来源实际森林入参 import market_sources,measure
from 形态输入单因素 import CAPTURE
from 旧突破候选回归验收 import check_before,read,write
from 尾段形态初判候选 import result
from scripts.v3_benchmark.modular_v5.contracts import Context,digest
from scripts.v3_benchmark.modular_v5.facts import plain

HERE=Path(__file__).resolve().parent
PROOF=HERE/'往返特征真实原行情补证.json'
CALIBRATION=HERE/'往返特征分来源校准.json'
GUARD=HERE/'九十根前已成交保护预检.json'
COORDINATES=HERE/'往返路径数值坐标复验.json'
WEIGHTS=HERE/'往返价位候选双头.joblib'
LOCK=HERE/'往返价位候选锁定.json'
PREVIOUS=HERE/'往返路径量化修复前'/'往返特征真实原行情补证.json'


def sha(p):
    return sha256(p.read_bytes()).hexdigest()


def candidate(chart,point,observed,models,definition):
    if established(chart,point):
        return None
    a,side=point[:2]
    index=observed['keys']
    actual=[float(observed['features'][index.index(v)]) for v in GROUP]
    cell=str(by_scope(actual))
    boundary=definition.get(cell,{}).get('short')
    if boundary is None:
        return None
    bars=chart['bars'][:a+1]
    values=np.r_[np.asarray(observed['features'],dtype=np.float32),
                 regime_features(bars,side),descriptors(bars,side)]
    scores=[float(h.predict_proba([values])[0,1]) for h in models]
    weight=sum(scores)/2
    return dict(p=scores,average=weight,threshold=boundary,counts=actual) if weight<boundary else None


def measure_at(chart,point):
    a,d,h=point
    ctx=Context.freeze(chart,a,d)
    assert digest(ctx.dataset)==h
    return measure(dict(chart=ctx.dataset,id=h,point=(a,d)))


def run(args):
    row,models,bands=args
    chart=row['chart']
    ref=tuple(row['point'])
    measured=measure_at(chart,ref)
    proof=candidate(chart,ref,measured,models,bands)
    if proof is None:
        return None
    source,earlier=automatic(chart)
    assert source==row['source']
    point=result(earlier)
    if point==(*ref,'S'):
        w=upstream.clock.runtime()
        improved=regrade(w,chart,*ref)
        assert result(improved)==(*ref,'C')
    else:
        improved=earlier
    return plain(dict(before=earlier,after=improved,proof=proof))


def parallel(items,models,bands):
    if not items:
        return []
    with ProcessPoolExecutor(min(6,len(items)),mp_context=get_context('spawn')) as pool:
        return list(pool.map(run,[(r,models,bands) for r in items]))


def audit(models,bands):
    by_ref={r['id']:r for r in read(HERE/'新来源早期真实输入.json')['rows']}
    prior={tuple(r['reference']):r for r in read(PREVIOUS)['rows']} if PREVIOUS.exists() else {}
    group=Counter()
    jobs=[]
    for r in market_sources():
        ref=(*r['point'],r['id'])
        observed=by_ref[r['id']]
        if observed['stage']!='S':
            continue
        group['early_s']+=1
        offered=candidate(r['chart'],ref,observed,models,bands)
        if not offered:
            continue
        jobs.append(dict(chart=r['chart'],point=ref,source=r['id'],expected=(*ref,r['truth']),
                         symbol=r['symbol'],nomination=offered))
    unseen=[r for r in jobs if r['expected'] not in prior]
    calculated={r['expected']:value for r,value in zip(unseen,parallel(unseen,models,bands),strict=True)}
    ledger=[]
    for r in jobs:
        group['nominated']+=1
        gold=r['expected']
        reused=gold in prior
        if reused:
            existing=prior[gold]
            old,new=(tuple(existing[k]) for k in ('before','after'))
            proof=r['nomination']
        else:
            got=calculated[gold]
            if got is None:
                continue
            old,new=(result(got[k]) for k in ('before','after'))
            proof=got['proof']
        same=old[:3]==gold[:3]
        group.update(reused=reused,aligned=same,changed=old!=new,actual_gain=old!=gold==new,
                     actual_loss=old==gold!=new)
        ledger.append(dict(symbol=r['symbol'],before=old,after=new,reference=gold,
                           proof=proof,reused_raw_outcome=reused))
        print(r['symbol'],gold[:2],gold[-1],old[:2],old[-1],new[-1],
              round(proof['average'],5),flush=True)
    write(PROOF,dict(stats=group,rows=ledger,models=sha(WEIGHTS),
                     input=sha(CALIBRATION),guard=sha(GUARD)))
    print(dict(group),flush=True)


def paths():
    f=(Path(__file__),WEIGHTS,CALIBRATION,GUARD,PROOF,COORDINATES,
       Path(established.__code__.co_filename),Path(measure.__code__.co_filename),
       Path(by_scope.__code__.co_filename),Path(descriptors.__code__.co_filename),
       Path(regrade.__code__.co_filename),CAPTURE,HERE/'本轮已验DL基线.py',receipt('development'))
    return {str(p):sha(p) for p in (*f,PREVIOUS) if p.exists()}


def evaluate(role,models,bands):
    assert read(LOCK)==paths()
    seal=sha(LOCK)
    if role=='validation':
        trained=read(HERE/'development-往返价位候选验收.json')
        assert trained['lock']==seal and trained['accepted']
    rows,started=accepted(role)
    cached={r['id']:r for r in read(CAPTURE)['rows'] if r['role']=='development'} if role=='development' else {}
    pending=[]
    reused=0
    for r in rows:
        key=r['id']
        p=result(started[key])
        chart=r['dataset']
        if p[-1]!='S' or established(chart,p):
            continue
        known=cached.get(key)
        if known and known['point']==list(p[:3]):
            reused+=1
            observed=dict(keys=known['feature_names'],features=known['feature_values'])
            if not candidate(chart,p,observed,models,bands):
                continue
        pending.append(dict(id=key,chart=chart,point=p[:3],source=r['input_sha']))
    decisions={}
    for r,new in zip(pending,parallel(pending,models,bands),strict=True):
        if new is None:
            continue
        k=r['id']
        check_before(started[k],new['before'])
        assert result(new['after'])==(*r['point'],'C')
        decisions[k]={name:new['after'][name] for name in BASE.PUBLIC if name in new['after']}
    scopes=BASE.scope_score(rows,started,started|decisions)
    safe=all(not s['losses'] for s in scopes.values())
    for scope in scopes.values():
        scope['gain_count']=len(scope['gains'])
        scope['loss_count']=len(scope['losses'])
        if role=='validation':
            del scope['gains'],scope['losses']
    a=scopes['all']
    write(HERE/f'{role}-往返价位候选验收.json',dict(lock=seal,baseline=sha(receipt(role)),
            accepted=safe,n=len(rows),reused=reused,actual=len(pending),changed=len(decisions),score=scopes))
    if role=='validation' and safe and a['gain_count']:
        write(HERE/'往返价位候选已验更新.json',dict(lock=seal,outputs=decisions))
    print(role,safe,len(pending),len(decisions),a['before']['dl_hit'],a['after']['dl_hit'],
          a['gain_count'],a['loss_count'],flush=True)


if __name__=='__main__':
    mode=sys.argv[1]
    bands=read(CALIBRATION)['groups']
    if mode=='supplement':
        if not WEIGHTS.exists():
            dev=[r for r in records() if r['role']=='development']
            models=train(np.stack([r['path'] for r in dev]),[r['truth']=='S' for r in dev])
            with WEIGHTS.open('xb') as f:
                joblib.dump(models,f)
        audit(joblib.load(WEIGHTS),bands)
    elif mode=='lock':
        p=read(PROOF)
        coords=read(COORDINATES)
        assert not coords['differences']
        assert coords['implementation']==sha(Path(descriptors.__code__.co_filename))
        assert p['models']==sha(WEIGHTS) and p['input']==sha(CALIBRATION) and p['guard']==sha(GUARD)
        n=p['stats']
        assert n['actual_gain']>0 and not n['actual_loss']
        write(LOCK,paths())
    else:
        assert mode in ('development','validation')
        evaluate(mode,joblib.load(WEIGHTS),bands)
