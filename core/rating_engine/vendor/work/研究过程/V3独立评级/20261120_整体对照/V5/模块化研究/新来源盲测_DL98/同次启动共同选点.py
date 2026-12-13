"""只有能提名同一启动内另一收线的三个投票器才需要运算。

动作组模型改选必定跨组，两处报价模型的约束是 ef <= early < late_start。
这两票都不可能投给同一启动中的另一根。
"""
import numpy as np
from scipy.special import log_softmax,logit
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from 原始行情推理 import ROOT,H,MODELS,read,digest,joblib
import 从候选收线反推整理末根 as reverse
import 将行情累计状态还原为逐根概率 as state
import 入口按相对报价的成交方式分工 as role


def observations(ds):
    pts,matrix=state.full_observations(ds)
    length=len(pts)//2
    return dict(long=matrix[:length],short=matrix[length:])


def prepare_votes(ids,meta,market,menus,refs,ends):
    if not set(ids)<={m['n'] for m in meta}:raise ValueError('Training outside development split')
    file=MODELS/f'启动内三票_{digest(list(ids))}.joblib'
    if file.exists():return joblib.load(file)
    xs={};delay={};forward={};features={};geo={};truth={}
    for j in ids:
        k=str(j);ds=market[k];m=menus[k];t,s,_=refs[j]['target']
        features[j]=observations(ds)
        if j in ends:
            e=ends[j];index,x=reverse.features(ds);xs[j]=x[index[t,s]]
            delay[j]=t-e;forward[j]=reverse.facts(ds['bars'],e,s)
        orig=read(ROOT/f'入口启动前原父窗长度/market_facts/{j:03}.json')
        assert digest(ds)==m['market_sha']==orig['market_sha'] and m['coords']==orig['coords']
        # The incumbent is used for representatives. The fitted role features are invariant to it.
        geo[j]=c=role.geometry(m,ds,orig,dict(bar=m['selected'][0],direction=m['selected'][1]))
        if (t,s) in c['pts']:truth[j]=int(c['roles'][c['pts'].index((t,s))])
    avail=tuple(xs);rev=make_pipeline(StandardScaler(),LogisticRegression(max_iter=2000))
    rev.fit(np.stack([xs[j] for j in avail]),[delay[j] for j in avail])
    role_ids=tuple(truth)
    prior=np.bincount([truth[j] for j in role_ids],minlength=6)+1
    pack=dict(reverse=rev,stop=reverse.fit(avail,forward,delay,'首次停止'),
      each=state.fit_each(features,refs,ids,'state'),point=state.fit(features,refs,ids,'point'),
      role=role.fit(geo,truth,role_ids,geo[ids[0]]['x'].shape[1]),prior=prior)
    joblib.dump(pack,file)
    return pack


def choose(ds,menu,starts,flat,back,models):
    if back!=flat or back!=tuple(menu['selected']):return back
    t,s=back;pts=[tuple(c[:2]) for c in menu['coords']]
    origin=starts[pts.index(back)]
    same=sorted({a for (a,b),start in zip(pts,starts,strict=True) if b==s and start==origin})
    if len(same)<2:return back
    g=role.geometry(menu,ds,menu,dict(bar=t,direction=s))
    sc,beta=models['role'];ix=g['ids'];prior=models['prior'][ix]
    adj=log_softmax(sc.transform(g['x'])@beta)-np.log(prior/prior.sum())
    weights=logit(np.clip(menu['probabilities'],1e-10,1-1e-10))+np.array([dict(zip(ix,adj))[r] for r in g['roles']])
    q=pts[max(menu['order'],key=lambda i:weights[i])]
    if q==back or q[1]!=s or q[0] not in same:return back
    x=observations(ds)[s]
    if 64+state.mass(models['each'].predict_proba(x)[:,1])!=q[0] or 64+int(np.argmax(models['point'].decision_function(x)))!=q[0]:return back
    index,x=reverse.features(ds);dscores=models['reverse'].predict(x[[index[a,s] for a in same]])
    stops=[]
    for a,delay in zip(same,dscores,strict=True):
        end=int(a-delay)
        if end<90:return back
        picked=end+reverse.select(reverse.facts(ds['bars'],end,s),models['stop'],'首次停止')
        stops.append(dict(t=a,reverse_stop=picked))
    return q if reverse.make_pick(t,stops,'reverse_stop')==q[0] else back
