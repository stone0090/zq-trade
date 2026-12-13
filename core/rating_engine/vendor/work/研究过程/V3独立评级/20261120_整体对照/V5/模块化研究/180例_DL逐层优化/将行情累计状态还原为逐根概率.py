from collections import Counter,defaultdict
import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.isotonic import isotonic_regression
from threadpoolctl import threadpool_limits

from 整图定位整理末根与评估收线 import full_observations
from 用整张图的前后状态定位评级时点 import fit,boundary
from 核验自动DL import HERE,ROOT,STUDY,Context,digest,read,save


def mass(p):
    # The evaluation clock is guaranteed to be inside the frozen interval.
    cdf=np.r_[0.,isotonic_regression(p[:-1]),1.]
    pmf=np.diff(cdf)
    assert pmf.min()>=-1e-12 and np.isclose(pmf.sum(),1.)
    return int(np.argmax(pmf))


def fit_each(cases,refs,ids,kind):
    xs=[];ys=[];weights=[]
    for j in ids:
        t,s,_=refs[j]['target'];x=cases[j][s];y=np.arange(len(x))+64>=t
        xs.append(x[:,:1] if kind=='time' else x);ys.append(y);weights.append(np.full(len(y),1./len(y)))
    estimator=HistGradientBoostingClassifier(max_iter=60,max_leaf_nodes=7,min_samples_leaf=15,
                       l2_regularization=1,learning_rate=.1,early_stopping=False,random_state=0)
    estimator.fit(np.vstack(xs),np.concatenate(ys),sample_weight=np.concatenate(weights))
    return estimator


def main():
    assert mass(np.array([.1,.15,.25,.33,.4]))==4
    assert mass(np.array([.1,.7,.65,.75,.9]))==1
    meta={m['n']:m for m in read(HERE/'正式180例清单.json')}
    previous=read(HERE/'整图目标动作前后状态的市场选择.json')
    refs={r['n']:r for r in read(HERE/'全180例给定入口的DL逐级核验.json')['rows']}
    data=read(STUDY.parents[1]/'GT独立判图/20261120_全库复判/读图行情.json')
    x={};heads={};out={}
    for n,m in meta.items():
        ds=data[str(n)];assert digest(ds)==m['sha']
        pts,z=full_observations(ds);length=len(pts)//2;x[n]=dict(long=z[:length],short=z[length:])
    for n,m in meta.items():
        k=str(n);z=previous[k];ids=tuple(z['training']);ds=data[k];t,s,sha=z['base']
        assert digest(Context.freeze(ds,t,s).dataset)==sha
        assert all(meta[j]['split']=='development' and meta[j]['cluster']!=m['cluster'] and meta[j]['symbol']!=m['symbol'] for j in ids)
        pts={}
        for kind in ('state','time'):
            for weight in ('balanced','each'):
                key=ids,kind,weight
                if key not in heads:
                    heads[key]=fit(x,refs,ids,kind) if weight=='balanced' else fit_each(x,refs,ids,kind)
                f=x[n][s][:,:1] if kind=='time' else x[n][s]
                model=heads[key];p=model.predict_proba(f)[:,1]
                logits=model.decision_function(f)
                change=64+boundary(logits)
                if weight=='balanced':assert change==z['picks'][kind][0]
                pts[f'{kind}/{weight}/boundary']=change;pts[f'{kind}/{weight}/mass']=64+mass(p)
        selected=pts['state/each/mass']
        pts['agreement']=selected if selected==z['picks']['point'][0] else t
        out[k]=dict(training=ids,base=z['base'],picks={a:[at,s,digest(Context.freeze(ds,at,s).dataset)] for a,at in pts.items()})
    save('累计状态的逐根概率市场选点.json',out)
    counts=defaultdict(Counter);changes=defaultdict(list)
    for n,m in meta.items():
        k=str(n);z=out[k];r=refs[n];base=z['base'];old=base==r['target'] and r['grade_hit']
        for arm,pt in z['picks'].items():
            aligned=pt==r['target'];hit=aligned and r['grade_hit']
            for split in ('all',m['split']):
                counts[arm+'/'+split].update(n=1,entry=aligned,dl=hit,old=old,changed=pt!=base)
            if hit!=old:changes[arm+'/'+m['split']+('/新增' if hit else '/退步')].append(n)
    save('累计状态解码的配对得失.json',dict(counts=counts,changes=changes))
    print({k:dict(v) for k,v in counts.items() if k.endswith('/all')});print({k:v for k,v in changes.items() if k.startswith('agreement')})


if __name__=='__main__':
    with threadpool_limits(limits=2):main()
