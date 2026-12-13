from core.rating_engine.paths import VENDOR_WORK_ROOT
from math import log
from pathlib import Path
import json
import numpy as np
from scripts.v3_benchmark.modular_v5.contracts import Context, digest

OUT = Path(__file__).resolve().parent
ROOT = OUT.parent
STUDY = ROOT.parents[1]
SRC = (VENDOR_WORK_ROOT / '研究过程/GT独立判图/20261120_全库复判')


def read(path):
    return json.loads(path.read_text())


def save(name, data):
    path = OUT/name
    if path.exists():
        assert read(path)==data
    else:
        path.write_text(json.dumps(data,ensure_ascii=False,indent=2))


def model(bars,span,side):
    if span is None or span[1]-span[0]<2 or side!='long':
        return None
    a,b = span
    pairs=np.array([[v['Open'],v['Close']] for v in bars[a:b+1]])
    body=np.abs(pairs[:,0]-pairs[:,1])
    if not np.any(body):
        return None
    floor=(np.median(body) or np.min(body[body>0]))/2
    mid=pairs.mean(axis=1)
    y=(mid-mid.mean())/floor
    n=len(y)
    t=np.arange(n)
    total=float(y@y)
    sy=np.r_[0.,np.cumsum(y)]
    sty=np.r_[0.,np.cumsum(y*t)]
    def bic(sse,k):
        variance=np.maximum(sse/n,1.)
        return n*np.log(variance)+sse/variance+k*log(n)
    candidates=[dict(shape='flat',bic=float(bic(total,1)),stage=None)]
    def fit(i,j,shape,k,force_up=True):
        # Basis values are 0 through i, rise to 1 at j, then stay at 1.
        length=j-i
        tail=n-1-j
        sx=(length+1)/2+tail
        sxx=(length+1)*(2*length+1)/(6*length)+tail
        xy=(sty[j+1]-sty[i+1]-i*(sy[j+1]-sy[i+1]))/length + sy[-1]-sy[j+1]
        xx=sxx-sx*sx/n
        xy=xy-sx*sy[-1]/n
        delta=xy/xx
        loss=bic(np.maximum(total-xy*delta,0.),k)
        if force_up:
            loss=np.where(delta>0,loss,np.inf)
        best=int(np.argmin(loss))
        if not np.isfinite(loss[best]):
            return
        lo=int(i[best]);hi=int(j[best])
        first=float(mid.mean()-sx[best]/n*delta[best]*floor)
        second=float(first+delta[best]*floor)
        up=second>first
        high=shape in ('rise_hold','both')
        low=shape in ('wait_rise','both')
        candidates.append(dict(shape=shape,bic=float(loss[best]),stage=('held' if high else 'pushing') if up else None,
                               left=[a,a+lo] if low else None,right=[a+hi,b] if high else None,
                               transition=[a+lo,a+hi],lower=first,upper=second))
    fit(np.array([0]),np.array([n-1]),'line',2,False)
    if n>=4:
        i=np.arange(2,n-1);fit(i,np.full_like(i,n-1),'wait_rise',3)
        j=np.arange(1,n-2);fit(np.zeros_like(j),j,'rise_hold',3)
    if n>=6:
        i,j=np.triu_indices(n-4,k=1)
        fit(i+2,j+2,'both',4)
    return min(candidates,key=lambda x:x['bic'])


def verify():
    # Brute-force least squares checks include all permitted knots on short windows.
    rng=np.random.default_rng(905)
    for n in (3,4,6,11,22):
        sequences=[rng.normal(size=n),np.r_[np.zeros(n//3),np.linspace(0,3,n-2*(n//3)),np.full(n//3,3)]]
        for seq in sequences:
            bars=[{'Open':v-.06,'Close':v+.06} for v in seq]
            fitted=model(bars,[0,n-1],'long')
            y=(seq-seq.mean())/(np.median([v['Close']-v['Open'] for v in bars])/2)
            t=np.arange(n)
            def criterion(sse,k):
                var=max(1.,sse/n)
                return n*log(var)+sse/var+k*log(n)
            values=[criterion(y@y,1)]
            for i in [0,*range(2,n-1)]:
                for j in [*range(i+1,n-2),n-1]:
                    x=np.clip((t-i)/(j-i),0.,1.)
                    X=np.column_stack([np.ones(n),x])
                    beta=np.linalg.lstsq(X,y,rcond=None)[0]
                    if (i>0 or j<n-1) and beta[1]<=0:
                        continue
                    residual=y-X@beta
                    values.append(criterion(residual@residual,2+int(i>0)+int(j<n-1)))
            assert np.isclose(fitted['bic'],min(values),atol=1e-8)


def run():
    verify()
    seg=read(ROOT/'LK尾部实体集中段独立定位/行情分段.json')
    market=read(SRC/'读图行情.json')
    old=read(ROOT/'LK回高以后横住与仍在推进/全部原注与独立评测.json')['rows']
    manifest={r['n']:r for r in read(STUDY/'manifest.json')}
    measured={}
    for key,row in seg.items():
        n,suffix=key.split('/')
        at,side=suffix.split('_')
        ctx=Context.freeze(market[n],int(at),side)
        assert row['input_sha']==digest(ctx.dataset)
        measured[key]=dict(sha=row['input_sha'],late=model(ctx.dataset['bars'],row['baseline'],side),
                           parent=model(ctx.dataset['bars'],row['span'],side))
    save('自动行情两段与过渡.json',measured)
    labels=[]
    for row in old:
        n=row['n']
        ann=read(SRC/f'{n:03}_逐维精读.json')
        assert digest(ann)==manifest[n]['annotation_sha']
        if row['quote']:
            assert row['quote'] in ann['lk_note']
        obs=measured[row['key']]
        assert obs['sha']==row['sha']
        labels.append(dict(n=n,split=row['split'],ref=row['ref'],source=row['source'],key=row['key'],quote=row['quote'],
                           old=row['segment']['stage'],late=(obs['late'] or {}).get('stage'),parent=(obs['parent'] or {}).get('stage')))
    stats={}
    for split in ('development','validation'):
        for label in ('held','pushing'):
            rows=[r for r in labels if r['split']==split and r['ref']==label]
            stats[f'{split}/{label}']={arm:[sum(r[arm]==label for r in rows),len(rows)] for arm in ('old','late','parent')}
    # Start of cited excursion, not a reference beginning for the flat portion.
    casebook={67:264,113:201,117:251,171:468}
    focal=[]
    for n,start in casebook.items():
        row=next(r for r in labels if r['n']==n)
        k=row['key'];z=seg[k];end=z['span'][1]
        cond=model(market[str(n)]['bars'],[start,end],'long')
        focal.append(dict(n=n,key=k,start=start,end=end,conditional=cond,automatic=measured[k],source=row['source']))
    save('原句核验与双段配对.json',dict(stats=stats,labels=labels,focal=focal))
    print(stats)
    for r in focal:
        print(r['n'],[(k,None if not m else (m['shape'],m.get('left'),m.get('right'),round(m.get('lower',0),3),round(m.get('upper',0),3))) for k,m in
                       [('late',r['automatic']['late']),('parent',r['automatic']['parent']),('given',r['conditional'])]])


if __name__=='__main__':
    run()
