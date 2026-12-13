"""Compare indirect before/after supervision with grading the actual 90th bar."""
from collections import Counter
import json
from pathlib import Path

import numpy as np
from sklearn.model_selection import GroupKFold

from 整段起点选择 import source,pools

HERE=Path(__file__).resolve().parent


def inputs():
    states,all_probes=pools()
    direct=[]
    for q in all_probes:
        if not q['aligned']:
            continue
        k=list(q['grid']).index(q['end']-89)
        vec=q['inputs'][k,1:]
        direct.append({key:q[key] for key in ('group','market','role','prior','truth','id')}|
                      dict(X=vec,y=q['truth']=='S'))
    manual=source.read(HERE/'跨市场固定入口DL参考.json')
    other=source.read(HERE/'未回补整根缺口全补证对照.json')['supplemental']
    receipt={r['symbol']:r for r in other if r['same_entry']}
    for q in source.read(HERE/'跨市场补证裸图输入.json'):
        mark=manual.get(q['symbol'])
        if q['symbol'] not in receipt or not mark:
            continue
        result=receipt[q['symbol']]
        assert result['truth']==mark
        ds=q['prefix']['dataset']
        x=source.arithmetic(ds['bars'],q['side'])
        f=source.geometry(x,q['end']-89,q['end'])
        assert f is not None
        direct.append(dict(group=ds['market']+'/'+ds['symbol'],market=ds['market'],
                           id=q['prefix']['sha256'],role='new-aux',truth=mark,
                           prior=result['before'],X=f[1:],y=mark=='S'))
    states=[dict(group=p['group'],market=p['market'],X=p['X'][1:],y=p['y']) for p in states
            if p['source'] in ('historical','confirmed_short')]
    return states,direct


def evaluation(data,tests,partitions):
    updates=[]
    for groups in partitions:
        train=[r for r in data if r['group'] not in groups]
        held=[r for r in tests if r['group'] in groups]
        if not held:
            continue
        weight=Counter(r['group'] for r in train)
        x=np.stack([r['X'] for r in train])
        y=[r['y'] for r in train]
        w=[1/weight[r['group']] for r in train]
        test=np.stack([r['X'] for r in held])
        prob=np.stack([source.method(h).fit(x,y,sample_weight=w).predict_proba(test)[:,1]
                       for h in ('extra-trees','hist')],axis=1)
        updates.extend((r,p) for r,p in zip(held,prob,strict=True))
    counter=Counter()
    changes=[]
    for r,p in updates:
        initial=r['prior']
        observed='S' if min(p)>=.9 else 'C' if max(p)<=.1 else initial
        correct=observed==r['truth']
        role=r['role']
        counter[role+'/n']+=1
        counter[role+'/prior']+=initial==r['truth']
        counter[role+'/after']+=correct
        if initial!=observed:
            counter[role+('/gain' if correct else '/loss')]+=1
            changes.append({k:r[k] for k in ('id','group','role','truth','prior')}|
                           dict(trial=observed,p=list(p)))
    return dict(counts=dict(counter),changes=changes)


def main():
    states,direct=inputs()
    regs=[r for r in direct if r['role']=='registered']
    markets=sorted({r['market'] for r in states+direct})
    groups=sorted({r['group'] for r in states+direct})
    partitions={
        'market':[{r['group'] for r in states+direct if r['market']==k} for k in markets],
        'group':[{groups[i] for i in idx} for _,idx in GroupKFold(6).split(groups,groups=groups)],
        'independent-complement':[{r['group'] for r in direct if r['role']!='registered'}],
    }
    reports={}
    for mode,held in partitions.items():
        for set_name,source in (('paired',states),('paired-and-actual',states+regs),('actual',regs)):
            trial=evaluation(source,direct,held)
            reports[mode+'/'+set_name]=trial
            print(mode,set_name,trial['counts'],flush=True)
    with (HERE/'第九十根直接监督源外.json').open('x') as f:
        json.dump(reports,f,ensure_ascii=False,allow_nan=False,indent=2)


if __name__=='__main__':
    main()
