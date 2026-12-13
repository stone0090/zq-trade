"""Training-side evaluation of the two-rail feature against prior quote geometry."""
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys

import numpy as np
from sklearn.model_selection import GroupKFold

HERE=Path(__file__).resolve().parent
PREV=HERE.parent/'20261201_DL起点配对'
sys.path.insert(0,str(PREV))
from 整段起点选择 import pools,source
from 第九十根直接监督 import inputs
from 足长共识验收 import BASE,FOLLOW,baseline
from 冻结评测 import expected,points
from 往返证据 import geometry


def samples():
    points_known,_=pools()
    _,direct=inputs()
    examples,_=source.examples()
    by_group=defaultdict(list)
    for row in examples:
        by_group[row['group']].append(row)
    known=[]
    for row in points_known:
        q=row['q']
        for chart in by_group[row['group']]:
            end=chart['end']
            vec=source.geometry(chart['matrix'],q,end)
            if vec is None or not np.array_equal(vec,row['X']):
                continue
            v=geometry(chart['matrix'],q,end)
            if v is not None:
                known.append({k:row[k] for k in ('group','market','source','y')}|
                             dict(quote=row['X'][1:],waves=v))
            break

    study,outputs=baseline('development')
    exact={}
    for row in study:
        datum=row['dataset']
        p=outputs[row['id']]['prediction']
        o=source.read(BASE/'development-实际结构'/f"{row['id']}.json")
        if points(p)==expected(o['truth'])[:3]:
            exact[row['id']]=(datum,p['direction'],o['auto']['end'])

    for pr in source.read(PREV/'跨市场补证裸图输入.json'):
        exact[pr['prefix']['sha256']]=(pr['prefix']['dataset'],pr['side'],pr['end'])

    additional={}
    for row in source.read(FOLLOW/'开发补充裸图输入.json'):
        additional[row['prefix']['sha256']]=row['prefix']['dataset']
    for row in source.read(BASE/'平台补证候选.json'):
        additional[row['prefix']['sha256']]=row['prefix']['dataset']
    _,probes=pools()
    for row in probes:
        if row['role']=='aux' and row['aligned']:
            exact[row['id']]=(additional[row['id']],row['coords'][1],row['end'])
    labeled=[]
    for r in direct:
        ds,side,end=exact[r['id']]
        m=source.arithmetic(ds['bars'][:end+1],side)
        q=end-89
        f=geometry(m,q,end)
        prior=source.geometry(m,q,end)
        assert prior is not None and np.array_equal(prior[1:],r['X'])
        if f is not None:
            labeled.append({k:v for k,v in r.items() if k!='X'}|dict(quote=r['X'],waves=f))
    return known,labeled


def check(fit,check_points,probes,axes,folds):
    stats=Counter()
    different=[]
    for excluded in folds:
        a=[r for r in fit if r['group'] not in excluded]
        q=[r for r in check_points if r['group'] in excluded]
        g=[r for r in probes if r['group'] in excluded]
        if not (q or g):
            continue
        w=Counter(r['group'] for r in a)
        x=lambda r: np.concatenate([r[k] for k in axes])
        matrix=np.stack([x(r) for r in a])
        te=np.stack([x(r) for r in q+g])
        y=[r['y'] for r in a]
        preds=np.stack([source.method(head).fit(matrix,y,sample_weight=[1/w[r['group']] for r in a])
                        .predict_proba(te)[:,1] for head in ('extra-trees','hist')],axis=1)
        for r,p in zip(q,preds[:len(q)],strict=True):
            k='balance' if r['y'] else 'approach'
            stats[k+'/n']+=1
            stats[k+'/match']+=int(r['y']==(p.mean()>=.5))
        for r,p in zip(g,preds[len(q):],strict=True):
            grade='S' if min(p)>=.90 else 'C' if max(p)<=.10 else r['prior']
            k=r['role']
            stats[k+'/n']+=1
            stats[k+'/prior']+=r['prior']==r['truth']
            stats[k+'/after']+=grade==r['truth']
            if grade!=r['prior']:
                stats[k+('/gain' if grade==r['truth'] else '/loss')]+=1
                different.append({f:r[f] for f in ('id','role','group','truth','prior')}|
                                 dict(grade=grade,certainty=list(p)))
    return dict(scores=dict(stats),changes=different)


def main():
    known,labeled=samples()
    gs=sorted({r['group'] for r in known+labeled})
    print('独立轮廓样本',len(known),'已对齐判级样本',dict(Counter(r['role'] for r in labeled)),flush=True)
    market=sorted({r['market'] for r in known+labeled})
    splits={'market':[{r['group'] for r in known+labeled if r['market']==k} for k in market],
            'symbol':[{gs[i] for i in ids} for _,ids in GroupKFold(6).split(gs,groups=gs)],
            'external':[{r['group'] for r in labeled if r['role']!='registered'}]}
    outputs={}
    schools={'quote':['quote'],'waves':['waves'],'combined':['quote','waves']}
    pool=[q for q in known if q['source'] in ('historical','confirmed_short')]
    direct=[q for q in labeled if q['role']=='registered']
    for sv,train in (('state',pool),('grade',direct)):
        for mode,partitions in splits.items():
            for name,axis in schools.items():
                result=check(train,[] if mode=='external' or sv=='grade' else pool,labeled,axis,partitions)
                outputs['/'.join([sv,mode,name])]=result
                print(sv,mode,name,result['scores'],flush=True)
    payload=json.dumps(outputs,ensure_ascii=False,allow_nan=False,indent=2)
    with (HERE/'往返开发及补证对照.json').open('x') as f:
        f.write(payload)


if __name__=='__main__':
    main()
