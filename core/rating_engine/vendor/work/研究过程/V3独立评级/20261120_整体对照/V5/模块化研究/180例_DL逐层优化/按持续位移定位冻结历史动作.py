from collections import Counter,defaultdict
import numpy as np
from scipy.optimize import minimize
from scipy.special import softmax,logsumexp
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits
from 核验自动DL import HERE,ROOT,STUDY,Context,digest,read,save


def detect(bars,accumulate):
    c=np.asarray([b['Close'] for b in bars]);h=np.asarray([b['High'] for b in bars]);l=np.asarray([b['Low'] for b in bars])
    prev=np.r_[c[0],c[:-1]]
    tr=np.maximum(h-l,np.maximum(abs(h-prev),abs(l-prev)))
    means=np.lib.stride_tricks.sliding_window_view(tr,32).mean(1)
    events=[]
    for s,side in ((1,'long'),(-1,'short')):
        run=0.;fired=False;start=peak=32;largest=0.
        for t in range(32,len(c)):
            scale=means[t-32]
            if scale<=0:run=0.;fired=False;continue
            step=s*(c[t]-prev[t])/scale-.5
            if not accumulate or run==0:
                start=peak=t;largest=step;fired=False;run=0.
            if step>largest:peak=t;largest=step
            run=max(0.,run+step)
            if run>=4 and not fired:
                events.append((start,t,peak,side,float(run),float(scale)));fired=True
    return sorted(events)


def menu(bars,events):
    c=np.array([b['Close'] for b in bars]);o=np.array([b['Open'] for b in bars])
    h=np.array([b['High'] for b in bars]);l=np.array([b['Low'] for b in bars])
    rows={}
    for a,t,peak,side,run,unit in events:
        s=1 if side=='long' else -1
        close=s*c;upper=s*(h if s==1 else l);lower=s*(l if s==1 else h)
        old=float(np.max(upper[max(0,a-90):a]))
        following=close[t+1:];before=s*o[a]
        for j in {a,t,peak}:
            feats=[j==a,j==t,j==peak,np.log1p(len(c)-1-j),np.log1p(t-a),
                   np.log1p(run),bool(len(following)),bool(np.any(following<=before))]
            move=np.array([close[j]-before,close[t]-old,close[j]-old,close[-1]-before,
                           np.max(close[t:])-close[t],np.min(close[t:])-close[t],close[-1]-close[t],
                           upper[j]-lower[j]])/unit
            key=(j,side);assert key not in rows
            rows[key]=[0.,*feats,*(np.sign(move)*np.log1p(np.abs(move)))]
    points=list(rows)+[None]
    x=np.array(list(rows.values())+[[1.,*([0.]*16)]])
    return points,x


def train(ids,raw,refs):
    weights=[np.full(len(raw[j][1]),1/len(raw[j][1])) for j in ids]
    scaler=StandardScaler().fit(np.vstack([raw[j][1] for j in ids]),sample_weight=np.concatenate(weights))
    data=[]
    for j in ids:
        points,x=raw[j];pt=tuple(refs[j]['target'][:2]);ix=points.index(pt) if pt in points else points.index(None)
        data.append((scaler.transform(x),ix))
    def loss(beta):
        total=.5*(beta@beta);grad=beta.copy()
        for x,i in data:
            z=x@beta;total+=logsumexp(z)-z[i];grad+=softmax(z)@x-x[i]
        return total,grad
    res=minimize(loss,np.zeros(data[0][0].shape[1]),jac=True,method='L-BFGS-B',options={'maxiter':1000,'ftol':1e-12})
    assert res.success
    return scaler,res.x


def main():
    meta={m['n']:m for m in read(HERE/'正式180例清单.json')}
    base=read(HERE/'同一启动三票换选的完整180例.json')
    src=read(STUDY.parents[1]/'GT独立判图/20261120_全库复判/读图行情.json')
    refs={r['n']:r for r in read(HERE/'全180例给定入口的DL逐级核验.json')['rows']}
    folds=read(HERE/'全收线仅行情选择与训练来源.json')['evidence']
    xs=defaultdict(dict);events=defaultdict(dict);heads={};out={}
    for n,m in meta.items():
        k=str(n);ds=src[k];bars=ds['bars'];assert digest(ds)==m['sha']
        for mode,acc in [('step',False),('sum',True)]:
            es=detect(bars,acc)
            t=len(bars)//2
            assert [v for v in es if v[1]<t]==detect(bars[:t],acc)
            mirror=[{'High':-b['Low'],'Low':-b['High'],'Close':-b['Close']} for b in bars]
            mirrored=[(v[0],v[1],v[2],'short' if v[3]=='long' else 'long') for v in detect(mirror,acc)]
            assert sorted(v[:4] for v in es)==sorted(mirrored)
            scaled=[{f:b[f]*2 for f in ('High','Low','Close')} for b in bars]
            assert [v[:4] for v in detect(scaled,acc)]==[v[:4] for v in es]
            xs[mode][n]=menu(bars,es);events[mode][n]=es
    for n,m in meta.items():
        k=str(n);b=base[k];old=[b['bar'],b['direction'],b['entry_sha']];ds=src[k]
        assert digest(Context.freeze(ds,*old[:2]).dataset)==old[2]
        ids=tuple(j for j in folds[k]['training'] if j!=58)
        assert all(meta[j]['cluster']!=m['cluster'] and meta[j]['symbol']!=m['symbol'] and meta[j]['split']=='development' for j in ids)
        arms={}
        for mode in xs:
            key=mode,ids
            if key not in heads:heads[key]=train(ids,xs[mode],refs)
            sc,beta=heads[key];pts,x=xs[mode][n];pt=pts[int(np.argmax(sc.transform(x)@beta))]
            at,s=pt or old[:2]
            arms[mode]=dict(events=events[mode][n],pick=[at,s,digest(Context.freeze(ds,at,s).dataset)],used=pt is not None)
        out[k]=dict(training=ids,old=old,arms=arms)
    save('持续位移的事件与源外选择.json',out)
    stats=defaultdict(Counter);changes=defaultdict(list);recoverable=defaultdict(list)
    for n,m in meta.items():
        k=str(n);r=refs[n];z=out[k];old=z['old']==r['target'] and r['grade_hit']
        can_fix=z['old']!=r['target'] and r['grade_hit']
        for arm,v in z['arms'].items():
            cover=tuple(r['target'][:2]) in xs[arm][n][0];pt=v['pick'];aligned=pt==r['target'];hit=aligned and r['grade_hit']
            if cover and can_fix:recoverable[arm].append(n)
            for g in ('all',m['split']):
                stats[arm+'/'+g].update(n=1,covered=cover,repairable=can_fix,reachable=can_fix and cover,dl=hit,entry=aligned,old=old,
                                         changed=pt!=z['old'],used=v['used'])
            if old!=hit:changes[arm+'/'+m['split']+('/新增' if hit else '/退步')].append(n)
    save('持续位移提名与严格DL得失.json',dict(counts=stats,changes=changes,recoverable=recoverable))
    print({k:dict(v) for k,v in stats.items() if k.endswith('/all')});print(dict(recoverable));print(dict(changes))


if __name__=='__main__':
    with threadpool_limits(limits=2):main()
