"""Capture the real first DL head and assess which input families drive its leaf scores."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor, as_completed
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path
import sys
from unittest.mock import patch

import numpy as np

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
sys.path[:0]=[str(ROOT/('20261201_DL'+step)) for step in ('主窗改判溯源','同入口窗','双次收线')]
from 主窗分歧逐层取证 import BASE, accepted, read, upstream
from 同入口窗对照 import expected, supplementary
from scripts.v3_benchmark.modular_v5.dl_feature_scope import EVENT, OLD_GRADES, schema

COUNT=('v3_count','w32_count','w64_count','w96_count')
GROUPS=('counts','trigger','old_dl','old_other','shape')
ARMS={'ordinary':(), 'ignore_trigger':('trigger',), 'ignore_old_other':('old_other',),
      'ignore_trigger_and_old_other':('trigger','old_other'),
      'counts_and_shape_only':('trigger','old_dl','old_other')}


def blocks(names):
    res=[]
    for f in names:
        if f in COUNT:
            group='counts'
        elif f in EVENT:
            group='trigger'
        elif f=='old_dl_grade':
            group='old_dl'
        elif f in OLD_GRADES:
            group='old_other'
        else:
            group='shape'
        res.append(group)
    return res


def explain_forest(model,x,names):
    types=blocks(names)
    if set(model.classes_)!={'C','S'} or not hasattr(model,'estimators_'):
        raise ValueError(f'Unexpected DL head {type(model)} {model.classes_}')
    positive=list(model.classes_).index('S')
    grouped=Counter()
    uses=Counter()
    importance=Counter()
    answers=Counter()
    for estimator in model.estimators_:
        tree=estimator.tree_
        mass=tree.weighted_n_node_samples
        left,right=tree.children_left,tree.children_right
        offered=tree.feature
        boundary=tree.threshold
        p=np.divide(tree.value[:,0,positive],tree.value[:,0,:].sum(axis=1))
        index=0
        grouped['start']+=float(p[0])
        while offered[index]>=0:
            feature=offered[index]
            dest=left[index] if x[feature]<=boundary[index] else right[index]
            difference=float(p[dest]-p[index])
            grouped[types[feature]]+=difference
            importance[names[feature]]+=difference
            uses[types[feature]]+=1
            index=dest

        def marginal(index,mask):
            f=offered[index]
            if f<0:
                return p[index]
            a,b=left[index],right[index]
            if types[f] in mask:
                return (marginal(a,mask)*mass[a]+marginal(b,mask)*mass[b])/mass[index]
            return marginal(a if x[f]<=boundary[index] else b,mask)

        for arm,mask in ARMS.items():
            answers[arm]+=float(marginal(0,mask))
    n=len(model.estimators_)
    amounts={k:v/n for k,v in grouped.items()}
    scores={k:v/n for k,v in answers.items()}
    real=float(model.predict_proba([x])[0,positive])
    assert abs(real-scores['ordinary'])<1e-12 and abs(real-sum(amounts.values()))<1e-12
    fields={n:importance[n]/len(model.estimators_) for n in names if n in importance}
    return amounts,scores,fields,dict(uses)


class Captured(Exception):
    """Stop isolated fixed-entry evaluation after the original DL head has scored."""


def measure(row):
    w=upstream.clock.runtime()
    from 固定行情入口的六维输出 import joint
    from scripts.v3_benchmark.modular_v5.facts import plain
    chart=row['chart']
    at,side,stamp=row['point']
    facts={}

    def observe(record, heads, dl_override=None):
        assert record['sha']==stamp
        assert dl_override is None
        vector=np.asarray(record['vector'],dtype=np.float32)
        names=schema(heads['features'])
        assert len(names)==len(vector)
        head=heads['grades']['dl']
        protected=bool(head.protected())
        grouped,base_arms,importance,paths=explain_forest(head.old,vector,names)
        indices=head.new.indices
        reduced=tuple(names[i] for i in indices)
        agg,new_arms,imp_new,path_new=explain_forest(head.new.model,head.new.transform([vector])[0],reduced)
        arms={key:p if protected else min(p,new_arms[key]) for key,p in base_arms.items()}
        arms.update(old_only=base_arms['ordinary'],new_only=new_arms['ordinary'],
                    either_head=max(base_arms['ordinary'],new_arms['ordinary']))
        actual=str(head.predict([vector])[0])
        assert (arms['ordinary']>.5)==(actual=='S')
        p_old=float(head.old.predict_proba([vector])[0,list(head.old.classes_).index('S')])
        p_new=float(head.new.predict_proba([vector])[0,list(head.new.classes_).index('S')])
        assert abs(p_old-base_arms['ordinary'])<1e-12 and abs(p_new-new_arms['ordinary'])<1e-12
        assert abs(float(head.predict_proba([vector])[0,list(head.classes_).index('S')])-arms['ordinary'])<1e-12
        enough=max(vector[names.index(k)] for k in COUNT)>=90
        facts.update(head=actual,before_text=actual if enough else 'C',
                     shares=grouped,arms=arms,feature_contribution=importance,paths=paths,
                     old_head=base_arms,new_head=new_arms,bridge_protects=protected,
                     new_contribution=agg,new_feature_contribution=imp_new,new_paths=path_new,
                     enough=bool(enough),counts={k:int(vector[names.index(k)]) for k in COUNT},
                     feature_values=vector.tolist(),feature_names=names)
        raise Captured

    with w.deps.threadpool_limits(limits=1):
        menu=w.ty.engine.menu(chart)
        with patch.object(joint,'score_entry',observe):
            try:
                w.deps.at(w.ty.bank,chart,menu,(at,side))
            except Captured:
                pass
    assert facts
    return plain({k:v for k,v in row.items() if k!='chart'}|facts)


def inputs():
    train, used=accepted('development')
    for r in train:
        id=r['id']
        actual=used[id]['prediction']
        point=BASE.points(actual)
        ref=expected(next(c for c in r['reference']['cells'] if c['dim']=='dl'))
        if point==ref[:3]:
            chart=r['dataset']
            yield dict(id=id,role='development',truth=ref[-1],point=point,
                       prior=actual['grades']['dl'],symbol=chart['symbol'],market=chart['market'],chart=chart)
    prior=ROOT/'20261201_DL同入口窗'
    refs={r['id']:r for r in read(prior/'实际判级对照.json')['rows'] if r['aligned']}
    for r in supplementary():
        if r['id'] in refs:
            a=refs.pop(r['id'])
            yield dict(id=r['id'],role=r['role'],truth=r['truth'],point=tuple(a['entry']),
                       prior=a['verdict'],symbol=r['symbol'],market=r['market'],chart=r['dataset'])
    assert not refs


def main():
    rows=list(inputs())
    scope=sys.argv[1] if len(sys.argv)>1 else 'all'
    if scope=='pilot':
        outside=[r for r in rows if r['role']!='development']
        rows=outside[:6]
    else:
        assert scope=='all'
    store=HERE/'逐例评分路径'
    store.mkdir(exist_ok=True)
    todo=[r for r in rows if not (store/(r['id']+'.json')).is_file()]
    with ProcessPoolExecutor(6) as pool:
        batch={pool.submit(measure,r):r for r in todo}
        for idx,job in enumerate(as_completed(batch),1):
            result=job.result()
            path=store/(result['id']+'.json')
            with path.open('x') as f:
                json.dump(result,f,ensure_ascii=False,allow_nan=False,indent=2)
            if idx%20==0 or idx==len(todo):
                print(idx,len(todo),flush=True)
    counts=Counter()
    details=[]
    for x in rows:
        row=read(store/(x['id']+'.json'))
        group='development' if row['role']=='development' else 'supplement'
        truth=row['truth']
        old=row['before_text']
        counts[group+'/n']+=1
        counts[group+'/head_hit']+=old==truth
        for arm,p in row['arms'].items():
            grade='S' if p>.5 and row['enough'] else 'C'
            counts[f'{group}/{arm}/hit']+=grade==truth
            if grade!=old:
                key='gain' if grade==truth else 'loss'
                counts[f'{group}/{arm}/{old}→{grade}/{key}']+=1
        details.append(row)
    with (HERE/('早期DL评分路径-'+scope+'.json')).open('x') as f:
        json.dump(dict(code=sha256(Path(__file__).read_bytes()).hexdigest(),counts=dict(counts),rows=details),f,
                  ensure_ascii=False,allow_nan=False,indent=2)
    print(dict(counts),flush=True)


if __name__=='__main__':
    main()
