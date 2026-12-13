from collections import Counter, defaultdict

import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from threadpoolctl import threadpool_limits

from 比较全收线候选 import quote_matrix
from 核验自动DL import Context, HERE, ROOT, STUDY, digest, read, save


def full_observations(ds):
    clocks, x=quote_matrix(ds)
    sides=x.reshape(2,-1,x.shape[1])
    columns=[sides]
    for ahead in (1,2,3):
        future=np.full_like(sides,np.nan)
        future[:,:-ahead]=sides[:,ahead:]
        columns.append(future)
    features=np.concatenate(columns,axis=2)
    return clocks,features.reshape(len(clocks),-1)


def after_window(case,end,side):
    count=len(case['clocks'])//2
    first=case['index'][end,side]
    last=count if side=='long' else 2*count
    indices=np.arange(first,last)
    delay=np.log1p(indices-first)
    x=case['x']
    return indices,np.column_stack([delay,np.broadcast_to(x[first],(len(indices),x.shape[1])),x[indices]])


def train(examples):
    x=[];labels=[];weights=[]
    for matrix,pos in examples:
        if len(matrix)<2:
            continue
        y=np.arange(len(matrix))==pos
        x.append(matrix);labels.append(y)
        weights.append(np.where(y,1.,1./(len(y)-1)))
    estimator=HistGradientBoostingClassifier(max_iter=60,max_leaf_nodes=7,min_samples_leaf=15,
         l2_regularization=1,learning_rate=.1,early_stopping=False,random_state=0)
    estimator.fit(np.vstack(x),np.concatenate(labels),sample_weight=np.concatenate(weights))
    return estimator


def fit(cases,train_ids,registry):
    direct=[];parent=[];endpoint=[]
    for j in train_ids:
        c=cases[j]; r=registry[j]; t,s=r['given']['at'],r['given']['side']; e=r['end']
        direct.append((c['x'],c['index'][t,s]));parent.append((c['x'],c['index'][e,s]))
        _,x=after_window(c,e,s)
        assert 0<=t-e<len(x)
        endpoint.append((x,t-e))
    return train(direct),train(parent),train(endpoint)


def choose_delay(case,e,s,model):
    idx,x=after_window(case,e,s)
    offset=0 if len(idx)==1 else int(np.argmax(model.predict_proba(x)[:,1]))
    return case['clocks'][int(idx[offset])]


def main():
    meta=read(HERE/'正式180例清单.json')
    folds=read(HERE/'全收线仅行情选择与训练来源.json')['evidence']
    current=read(HERE/'相邻外沿候选完整180例.json')
    src=read(STUDY.parents[1]/'GT独立判图/20261120_全库复判/读图行情.json')
    docs=read(ROOT/'当前定位覆盖与排序复核/sealed_market_choices.json')
    onset=read(ROOT/'公共入口_启动首根与评估收线的独立可达性/全候选市场首根.json')
    registry={r['n']:r for r in read(ROOT/'DL整理数到启动前还是评估收线/冻结父窗右端与源外选择.json')['rows']}
    cases={}
    for m in meta:
        n=m['n'];k=str(n);ds=src[k];d=docs[k];o=onset[k];b=current[k];t=b['bar'];s=b['direction']
        assert digest(ds)==m['sha']==d['market_sha']==o['sha'] and digest(d['coords'])==o['coords_sha']
        assert digest(Context.freeze(ds,t,s).dataset)==b['entry_sha']
        i=next(i for i,c in enumerate(d['coords']) if c[:2]==[t,s])
        clocks,x=full_observations(ds)
        cases[n]=dict(clocks=clocks,index={c:i for i,c in enumerate(clocks)},x=x,
                      base=(t,s),anchor=(o['start'][i]-1,s),m=m)
        if n in registry:
            r=registry[n];g=r['given']
            assert g['sha']==digest(Context.freeze(ds,g['at'],g['side']).dataset)
            assert {(f['start'],f['end']) for f in r['refs']}=={(r['left'],r['end'])}
    models={};output={};given={}
    for n,c in cases.items():
        use=tuple(j for j in folds[str(n)]['training'] if j in registry)
        assert all(cases[j]['m']['cluster']!=c['m']['cluster'] and cases[j]['m']['symbol']!=c['m']['symbol']
                   and cases[j]['m']['split']=='development' for j in use)
        if use not in models:models[use]=fit(cases,use,registry)
        d,p,e=models[use]
        direct=c['clocks'][int(np.argmax(d.predict_proba(c['x'])[:,1]))]
        anchor=c['clocks'][int(np.argmax(p.predict_proba(c['x'])[:,1]))]
        full=choose_delay(c,*anchor,e)
        output[str(n)]=dict(training=use,base=c['base'],machine_end=c['anchor'],learned_end=anchor,
                  arms=dict(direct=direct,two_step=full,consensus=full if c['anchor']==anchor else c['base']))
    save('整理末根两步定位的市场选择.json',output)
    for n,c in cases.items():
        if n not in registry:continue
        r=registry[n];s=r['given']['side'];end=r['end']
        model=models[tuple(output[str(n)]['training'])][2]
        given[n]=choose_delay(c,end,s,model)
    truth=read(HERE/'全180例给定入口的DL逐级核验.json')['rows']
    totals=defaultdict(Counter);changes=defaultdict(list)
    for r in truth:
        n=r['n'];s=output[str(n)];target=tuple(r['target'][:2]);m=cases[n]['m']
        was=s['base']==target
        label='原已对齐' if was else ('曾被首选' if r['ever'] else '从未首选') if r['grade_hit'] else '另有等级错'
        for group in ('all',m['split'],label):
            c=totals[group];c.update(n=1,old=was,agree=s['learned_end']==s['machine_end'])
            for arm,pt in s['arms'].items():
                hit=pt==target;c[arm]+=hit
                if hit!=was and group==m['split']:
                    changes[arm+'/'+group+('/新增' if hit else '/退步')].append(n)
            if n in given:
                end=registry[n]['end'];pair=(end,target[1])
                c.update(registered=1,parent_found=s['learned_end']==pair,
                         delay_given=given[n]==target,plus_one=(min(end+1,cases[n]['clocks'][-1][0]),target[1])==target,
                         machine_parent=s['machine_end']==pair)
    save('整理末根与评估收线的分步得失.json',dict(counts=totals,changes=changes,given=given))
    print(dict(totals));print(dict(changes))


if __name__=='__main__':
    with threadpool_limits(limits=2):
        main()
