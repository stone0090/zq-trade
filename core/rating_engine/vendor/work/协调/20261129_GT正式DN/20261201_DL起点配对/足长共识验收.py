"""An isolated S release using training-only boundary evidence at the 90th bar."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import sys

import joblib
import numpy as np

from 整段起点选择 import source,pools
from 冻结评测 import metrics,points

HERE=Path(__file__).resolve().parent
BASE,FOLLOW,read=source.BASE,source.FOLLOW,source.read
LOCK=HERE/'足长共识冻结.json'
BANK=HERE/'足长共识模型.joblib'
MIN_CONFIDENCE=.90


def fingerprint(files):
    return {str(path):sha256(path.read_bytes()).hexdigest() for path in files}


def baseline(role):
    dataset=read(BASE/(role+'-冻结输入.json'))
    a=read(BASE/(role+'-单因素门禁.json'))['recomputed']
    b=read(FOLLOW/(role+'-换层门禁验收.json'))['actual']
    outputs={r['id']:b[r['id']]['outcome'] if r['id'] in b else a.get(r['id'],r['live']) for r in dataset}
    return dataset,outputs


def evidence(bank,market,p,end):
    if p['grades']['dl']!='C' or not 0<=end<p['bar']:
        return None
    matrix=source.arithmetic(market['bars'][:end+1],p['direction'])
    f=source.geometry(matrix,end-89,end)
    if f is None:
        return None
    confidence=[float(head.predict_proba(f[None,1:])[0,1]) for head in bank]
    return {'q':end-89,'end':end,'confidence':confidence} if min(confidence)>=MIN_CONFIDENCE else None


def prepare():
    train,probes=pools()
    train=[r for r in train if r['source'] in ('historical','confirmed_short')]
    weights=Counter(r['group'] for r in train)
    matrix=np.stack([r['X'][1:] for r in train])
    labels=[r['y'] for r in train]
    mass=[1/weights[r['group']] for r in train]
    bank=[source.method(head).fit(matrix,labels,sample_weight=mass) for head in ('extra-trees','hist')]
    results={}
    for r in probes:
        if not r['aligned'] or r['prior']!='C':
            continue
        q0=list(r['grid']).index(r['end']-89)
        vector=r['inputs'][q0:q0+1,1:]
        probs=[float(head.predict_proba(vector)[0,1]) for head in bank]
        if min(probs)>=MIN_CONFIDENCE:
            results[r['id']]={k:r[k] for k in ('group','role','truth','end')}|{'confidence':probs}
    grouped=Counter((v['role'],'gain' if v['truth']=='S' else 'loss') for v in results.values())
    report={'fitted_points':len(train),'groups':len(weights),
            'hits':results,'threshold':MIN_CONFIDENCE,'result':{'/'.join(k):v for k,v in grouped.items()}}
    print(report,flush=True)
    with (HERE/'足长共识开发预检.json').open('x') as f:
        json.dump(report,f,ensure_ascii=False,allow_nan=False,indent=2)
    # Supplemental price data and labels enter only the ship/no-ship check.
    if grouped['registered','loss'] or grouped['aux','loss'] or not (grouped['aux','gain'] or grouped['registered','gain']):
        return
    joblib.dump(bank,BANK)
    files=[Path(__file__).resolve(),HERE/'起点前后配对.py',HERE/'整段起点选择.py',
           BASE/'development-冻结输入.json',source.LEFT,source.ADDED/'新增参考.json',
           HERE/'足长共识开发预检.json',BANK,BASE/'候选验收冻结.json',FOLLOW/'候选冻结.json']
    proof={'confidence':MIN_CONFIDENCE,'sha':fingerprint(files)}
    with LOCK.open('x') as f:
        json.dump(proof,f,ensure_ascii=False,indent=2)


def qualify(rows):
    sys.path.insert(0,str(FOLLOW))
    from 同段换层候选 import runtime
    worker=runtime()
    results=[]
    with worker.deps.threadpool_limits(limits=1):
        for row,outcome,q in rows:
            p=outcome['prediction']
            m=row['dataset']
            at,side,prefix=points(p)
            base=worker.deps.at(worker.ty.bank,m,worker.ty.engine.menu(m),(at,side),'S')
            assert points(base)==(at,side,prefix) and base['grades']['dl']=='S'
            sf=worker.ty.sf.rate(m,base)
            final=worker.rate(m,sf)
            assert points(final['prediction'])==(at,side,prefix)
            results.append((row['id'],{'output':final,'evidence':q}))
    return results


def validate(role):
    assert role in ('development','validation')
    locked=read(LOCK)
    paths=[Path(p) for p in locked['sha']]
    assert fingerprint(paths)==locked['sha'] and locked['confidence']==MIN_CONFIDENCE
    bank=joblib.load(BANK)
    rows,orig=baseline(role)
    work=[]
    for r in rows:
        p=orig[r['id']]['prediction']
        obs=read(BASE/(role+'-实际结构')/f"{r['id']}.json")
        assert points(p)==points(obs['live'])
        latest=obs['auto']['end']
        ev=evidence(bank,r['dataset'],p,latest)
        if ev is not None:
            work.append((r,orig[r['id']],ev))
    rebuilt={}
    if work:
        with ProcessPoolExecutor(min(len(work),6)) as pool:
            for res in pool.map(qualify,[[job] for job in work]):
                rebuilt.update(dict(res))
    outputs={**orig,**{key:r['output'] for key,r in rebuilt.items()}}
    before,prior=metrics(rows,orig)
    after,new=metrics(rows,outputs)
    changes=[]
    for r in rows:
        k=r['id']
        if k in rebuilt:
            changes.append({'symbol':r['dataset']['symbol'],'id':k,'before':prior[k],'after':new[k],
                            'opportunity':[r['reference'].get('group'),orig[k]['prediction']['group'],
                                           outputs[k]['prediction']['group']]})
    gained=[r['symbol'] for r in changes if not r['before']['dl'] and r['after']['dl']]
    lost=[r['symbol'] for r in changes if any(v and not r['after'][d] for d,v in r['before'].items())]
    report={'before':before,'after':after,'gained':gained,'lost':lost,'changes':changes,'actual':rebuilt}
    with (HERE/(role+'-足长共识验收.json')).open('x') as f:
        json.dump(report,f,ensure_ascii=False,allow_nan=False,indent=2)
    print(role,before['dl_hit'],after['dl_hit'],'changed',len(changes),'gain',gained,'loss',lost,flush=True)


if __name__=='__main__':
    if sys.argv[1]=='prepare':
        prepare()
    else:
        validate(sys.argv[1])
