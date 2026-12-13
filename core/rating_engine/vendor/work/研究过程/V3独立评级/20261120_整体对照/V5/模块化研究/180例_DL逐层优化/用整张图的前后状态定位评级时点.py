from collections import Counter,defaultdict

import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from threadpoolctl import threadpool_limits

from 整图定位整理末根与评估收线 import full_observations
from 核验自动DL import HERE,ROOT,STUDY,Context,digest,read,save


def fit(observations,refs,training,arm):
    xs=[];ys=[];weights=[]
    for n in training:
        t,s,_=refs[n]['target']
        x=observations[n][s]
        i=np.arange(len(x))+64
        assert t in i
        y=i==t if arm=='point' else i>=t
        pos=int(y.sum());neg=len(y)-pos
        assert pos and neg
        xs.append(x[:,:1] if arm=='time' else x)
        ys.append(y);weights.append(np.where(y,.5/pos,.5/neg))
    model=HistGradientBoostingClassifier(max_iter=60,max_leaf_nodes=7,min_samples_leaf=15,
                       l2_regularization=1,learning_rate=.1,early_stopping=False,random_state=0)
    model.fit(np.vstack(xs),np.concatenate(ys),sample_weight=np.concatenate(weights))
    return model


def boundary(logits):
    # Moving the boundary beyond a candle exchanges its positive for negative log score.
    return int(np.argmin(np.r_[0.,np.cumsum(logits[:-1])]))


def main():
    example=np.array([-1.,-.3,.4,1.7,.2])
    for v in (example,-example,example*.1):
        direct=[-np.logaddexp(0,v[:i]).sum()-np.logaddexp(0,-v[i:]).sum() for i in range(len(v))]
        assert boundary(v)==int(np.argmax(direct))
    meta={r['n']:r for r in read(HERE/'正式180例清单.json')}
    base=read(HERE/'晚次收回的全链探索候选180例.json')
    src=read(STUDY.parents[1]/'GT独立判图/20261120_全库复判/读图行情.json')
    folds=read(HERE/'全收线仅行情选择与训练来源.json')['evidence']
    refs={r['n']:r for r in read(HERE/'全180例给定入口的DL逐级核验.json')['rows']}
    x={};models={};out={}
    for n,m in meta.items():
        ds=src[str(n)];assert digest(ds)==m['sha']
        pts,z=full_observations(ds);length=len(pts)//2
        assert pts[0]==(64,'long') and pts[length]==(64,'short') and pts[-1][0]==len(ds['bars'])-1
        x[n]=dict(long=z[:length],short=z[length:])
        t,s,sha=refs[n]['target'];assert digest(Context.freeze(ds,t,s).dataset)==sha
    for n,m in meta.items():
        k=str(n);ds=src[k];b=base[k];t=b['bar'];s=b['direction']
        assert digest(Context.freeze(ds,t,s).dataset)==b['entry_sha']
        train=tuple(folds[k]['training'])
        assert all(meta[j]['split']=='development' and meta[j]['cluster']!=m['cluster'] and meta[j]['symbol']!=m['symbol'] for j in train)
        ts={}
        for arm in ('point','state','time'):
            key=train,arm
            if key not in models:models[key]=fit(x,refs,train,arm)
            features=x[n][s][:,:1] if arm=='time' else x[n][s]
            logits=models[key].decision_function(features)
            ts[arm]=64+(int(np.argmax(logits)) if arm=='point' else boundary(logits))
        ts['agreement']=ts['state'] if ts['point']==ts['state'] else t
        out[k]=dict(base=[t,s,b['entry_sha']],training=train,picks={
          a:[i,s,digest(Context.freeze(ds,i,s).dataset)] for a,i in ts.items()})
    save('整图目标动作前后状态的市场选择.json',out)
    stats=defaultdict(Counter);changes=defaultdict(list)
    for n,m in meta.items():
        k=str(n);z=out[k];r=refs[n];was=z['base']==r['target'] and r['grade_hit']
        for name,pt in z['picks'].items():
            aligned=pt==r['target'];hit=aligned and r['grade_hit']
            for split in ('all',m['split']):
                stats[name+'/'+split].update(n=1,old=was,entry=aligned,dl=hit,changed=pt!=z['base'])
            if hit!=was:changes[name+'/'+m['split']+('/新增' if hit else '/退步')].append(n)
    assert stats['agreement/all']['old']==135
    save('整图动作前后状态定位的严格DL得失.json',dict(counts=stats,changes=changes))
    print({k:dict(v) for k,v in stats.items() if k.endswith('/all')});print({k:v for k,v in changes.items() if k.startswith('agreement')})


if __name__=='__main__':
    with threadpool_limits(limits=2):main()
