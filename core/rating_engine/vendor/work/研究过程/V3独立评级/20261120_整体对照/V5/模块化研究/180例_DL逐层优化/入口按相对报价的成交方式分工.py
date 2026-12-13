from collections import Counter,defaultdict
import numpy as np
from scipy.optimize import minimize
from scipy.special import logsumexp
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits
from 核验自动DL import HERE,ROOT,STUDY,Context,digest,read,save


def role(bar,s,edge):
    sign=1 if s=='long' else -1
    e=round(sign*edge,5)
    o,c,h,l=[round(sign*bar[f],5) for f in ('Open','Close','High' if sign==1 else 'Low','Low' if sign==1 else 'High')]
    if o>e:
        if c<=e:return 3
        return 5 if l>e else 4
    if c>e:return 2
    return 1 if h>=e else 0


def geometry(doc,ds,raw,b):
    pts=[tuple(p[:2]) for p in doc['coords']]
    rs=np.array([role(ds['bars'][t],s,edge) for t,s,edge,_ in doc['coords']])
    clocks=np.array([p[0] for p in pts]);x=np.asarray(raw['original16']);assert np.isfinite(x).all()
    rows=[];ids=[];representatives={}
    for r in sorted(set(rs.tolist())):
        mask=rs==r; ix=np.flatnonzero(mask);recent=max(clocks[ix]);last=ix[clocks[ix]==recent]
        short=[np.log1p(len(ix)),np.log1p(len(ds['bars'])-1-recent)]
        features=np.r_[np.eye(6)[r],short,x[last].mean(0),x[ix].mean(0)]
        rows.append(features);ids.append(r)
        representatives[r]=pts[next(i for i in doc['order'] if rs[i]==r)]
    incumbent=b['bar'],b['direction'];rep=int(rs[pts.index(incumbent)])
    representatives[rep]=incumbent
    return dict(pts=pts,roles=rs,ids=ids,x=np.stack(rows),rep=representatives,baseline=rep)


def fit(cases,refroles,training,width):
    xs=[cases[j]['x'][:,:width] for j in training]
    scaler=StandardScaler().fit(np.vstack(xs),sample_weight=np.concatenate([np.full(len(x),1./len(x)) for x in xs]))
    xs=[scaler.transform(x) for x in xs]
    targets=[cases[j]['ids'].index(refroles[j]) for j in training]
    sizes=np.array([len(x) for x in xs]);starts=np.r_[0,np.cumsum(sizes[:-1])]
    group=np.repeat(np.arange(len(xs)),sizes);positive=starts+targets;x=np.vstack(xs)
    def score(beta):
        logits=x@beta
        maximum=np.maximum.reduceat(logits,starts);w=np.exp(logits-maximum[group])
        sums=np.add.reduceat(w,starts);res=w/sums[group];res[positive]-=1
        return np.sum(maximum+np.log(sums)-logits[positive])+.5*(beta@beta),x.T@res+beta
    beta=np.zeros(width);v=np.cos(np.arange(width))/np.sqrt(width)
    eps=1e-5
    np.testing.assert_allclose((score(beta+eps*v)[0]-score(beta-eps*v)[0])/(2*eps),score(beta)[1]@v,atol=1e-6)
    result=minimize(score,beta,jac=True,method='L-BFGS-B',options=dict(maxiter=1000,ftol=1e-12))
    assert result.success
    return scaler,result.x


def main():
    meta={r['n']:r for r in read(HERE/'正式180例清单.json')}
    base=read(HERE/'晚次收回的全链探索候选180例.json')
    src=read(STUDY.parents[1]/'GT独立判图/20261120_全库复判/读图行情.json')
    docs=read(ROOT/'当前定位覆盖与排序复核/sealed_market_choices.json')
    refs={r['n']:r for r in read(HERE/'全180例给定入口的DL逐级核验.json')['rows']}
    folds=read(HERE/'全收线仅行情选择与训练来源.json')['evidence']
    cases={};refroles={};heads={};out={}
    for n,m in meta.items():
        k=str(n);d=docs[k];ds=src[k];f=read(ROOT/f'入口启动前原父窗长度/market_facts/{n:03}.json')
        assert digest(ds)==m['sha']==f['market_sha']==d['market_sha'] and f['coords']==d['coords']
        c=geometry(d,ds,f,base[k]);cases[n]=c
        t,s,sha=refs[n]['target'];assert digest(Context.freeze(ds,t,s).dataset)==sha
        if (t,s) in c['pts']:refroles[n]=int(c['roles'][c['pts'].index((t,s))])
    for n,m in meta.items():
        k=str(n);c=cases[n];ds=src[k];ids=tuple(j for j in folds[k]['training'] if j in refroles)
        assert all(meta[j]['split']=='development' and meta[j]['symbol']!=m['symbol'] and meta[j]['cluster']!=m['cluster'] for j in ids)
        picks={};roles={}
        for mode,width in [('count',8),('market',c['x'].shape[1])]:
            if (ids,mode) not in heads:heads[ids,mode]=fit(cases,refroles,ids,width)
            scaler,beta=heads[ids,mode];i=int(np.argmax(scaler.transform(c['x'][:,:width])@beta))
            r=c['ids'][i];t,s=c['rep'][r];roles[mode]=r
            picks[mode]=[t,s,digest(Context.freeze(ds,t,s).dataset)]
        out[k]=dict(training=ids,base_role=c['baseline'],role=roles,picks=picks,
                    representatives={str(r):p for r,p in c['rep'].items()})
    save('六类候选动作的市场路由.json',out)
    stats=defaultdict(Counter);changes=defaultdict(list);targets={}
    for n,m in meta.items():
        k=str(n);b=base[k];c=cases[n];z=out[k];r=refs[n];cl=[b['bar'],b['direction'],b['entry_sha']]
        assert digest(Context.freeze(src[k],*cl[:2]).dataset)==cl[2]
        old=cl==r['target'] and r['grade_hit'];expected=refroles.get(n)
        best=c['rep'][expected] if expected is not None else tuple(cl[:2])
        oracle=[*best,digest(Context.freeze(src[k],*best).dataset)]
        targets[k]=dict(expected_role=expected,representative=oracle)
        arms=dict(base=cl,given=oracle,**z['picks'])
        for mode,pt in arms.items():
            pr=c['baseline'] if mode=='base' else expected if mode=='given' else z['role'][mode]
            aligned=pt==r['target'];hit=aligned and r['grade_hit']
            for split in ('all',m['split']):
                stats[mode+'/'+split].update(n=1,eligible=expected is not None,role=expected is not None and pr==expected,
                                             entry=aligned,dl=hit,old=old,changed=pt!=cl)
            if hit!=old:changes[mode+'/'+m['split']+('/新增' if hit else '/退步')].append(n)
    save('六类动作条件上限与源外自动得失.json',dict(counts=stats,changes=changes,reference=targets))
    print({k:dict(v) for k,v in stats.items() if k.endswith('/all')});print({k:v for k,v in changes.items() if k.startswith('given')})


if __name__=='__main__':
    with threadpool_limits(limits=2):main()
