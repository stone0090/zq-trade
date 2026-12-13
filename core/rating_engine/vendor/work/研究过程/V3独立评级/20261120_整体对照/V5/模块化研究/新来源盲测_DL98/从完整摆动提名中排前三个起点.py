from collections import Counter,defaultdict
from functools import lru_cache
import json
import numpy as np
from scipy.special import softmax
from sklearn.ensemble import HistGradientBoostingClassifier
from 研究范围 import H,OUT,STUDY,MARKET,scope,Context,digest
from 已完成摆动归属 import path,feature,measure_entry,read
from threadpoolctl import threadpool_limits


def matrix(bars,side,end):
    rec=path(bars,side,end,2.);prices,turn=rec;points=sorted({j for p in turn for j in p[:2]})
    vol=np.log1p([b['Volume'] for b in bars[:end+1]])
    by_q=defaultdict(list)
    for j,(peak,confirm,sign,level) in enumerate(turn):
        for q in (peak,confirm):by_q[q].append((j,peak,confirm,sign,level))
    price=[];age=[]
    for q in points:
        vals=[]
        for width in (4,16,32):
            before=prices[max(0,q-width):q+1];after=prices[q:min(end,q+width)+1]
            for x in (before,after):
                move=x[-1]-x[0];travel=np.sum(abs(np.diff(x)))
                vals.extend([move/max(1.,travel),move,np.ptp(x),np.median(x)-prices[q]])
            vals.append(vol[q]-np.median(vol[max(0,q-width):min(len(vol),q+width+1)]))
        entry=by_q[q][-1];j,p,f,s,level=entry
        vals.extend([q==p,q==f,s,prices[q]-level,abs(prices[f]-prices[p])])
        for lag in (-2,-1,1,2):
            # Missing adjacent turn is observable; use zero displacement.
            i=j+lag;vals.append(turn[i][3]-level if 0<=i<len(turn) else 0.)
        price.append(np.r_[feature(rec,q),np.sign(vals)*np.log1p(abs(np.array(vals)))])
        age.append([np.log1p(end-q),q/(end+1)])
    return dict(points=np.array(points,dtype=int),price=np.array(price),age=np.array(age),end=end)


def main():
    meta=scope('development');data=read(MARKET);refs={c['n']:c for c in read(STUDY/'full-visits-cells.json') if c['dim']=='dl'}
    reg={r['n']:r for r in read(H.parent/'DL整理数到启动前还是评估收线/冻结父窗右端与源外选择.json')['rows']}
    prior=read(H/'九十根边界反收后完整180例.json')
    rows={}
    for m in meta:
        n=m['n'];k=str(n);r=refs[n];ds=data[k];p=prior[k];ctx=Context.freeze(ds,r['at'],r['side'])
        assert digest(ds)==m['sha'] and digest(ctx.dataset)==r['input_sha']
        x=matrix(ctx.dataset['bars'],r['side'],reg[n]['end']) if n in reg else None
        context=Context.freeze(ds,p['bar'],p['direction']);assert digest(context.dataset)==p['entry_sha']
        end=p['bar']-int(measure_entry(context.dataset['bars'],p['direction'])['proposal_bars'])
        aligned=(r['at'],r['side'],r['input_sha'])==(p['bar'],p['direction'],p['entry_sha'])
        auto=x if x is not None and aligned and end==x['end'] else matrix(context.dataset['bars'],p['direction'],end)
        rows[n]=dict(source=m['cluster'],symbol=m['symbol'],given=x,auto=auto,old=p['grades']['dl'],expected=r['reference'],aligned=aligned)
    @lru_cache(maxsize=8)
    def fit(ids,kind):
        xs=[];ys=[];ws=[];source_n=Counter(rows[j]['source'] for j in ids)
        for j in ids:
            z=rows[j]['given'];y=np.abs(z['points']-reg[j]['left'])<=3
            if not y.any() or y.all():continue
            xs.append(z[kind]);ys.append(y);ws.append(np.where(y,.5/y.sum(),.5/(~y).sum())/source_n[rows[j]['source']])
        head=HistGradientBoostingClassifier(max_iter=60,max_leaf_nodes=7,min_samples_leaf=12,l2_regularization=1,learning_rate=.1,early_stopping=False,random_state=0)
        return head.fit(np.vstack(xs),np.concatenate(ys),sample_weight=np.concatenate(ws))
    results={};scores=defaultdict(Counter)
    for n,r in rows.items():
        ids=tuple(j for j,b in rows.items() if b['given'] is not None and b['source']!=r['source'] and b['symbol']!=r['symbol'])
        result={}
        for kind in ('price','age'):
            head=fit(ids,kind)
            for name in ('given','auto'):
                view=r[name]
                if view is None:continue
                pts=view['points'];st=scores[kind+'/'+name]
                if not len(pts):
                    st.update(n=1,missing=1)
                    if name=='auto':
                        for cut in (.9,.95,.975):
                            before=r['aligned'] and r['old']==r['expected']
                            scores[kind+'/'+str(cut)].update(n=1,before=before,strict=before,gain=0,loss=0)
                    continue
                logits=head.decision_function(view[kind]);order=np.argsort(-logits,kind='stable');first=pts[order[:3]]
                long=view['end']-pts+1>=90;prob=float(softmax(logits)[long].sum());label=r['expected']=='S'
                st.update(n=1,letter=bool(long[order[0]])==label)
                if name=='given':
                    gaps=abs(first-reg[n]['left']);st.update(first_exact=int(gaps[0])==0,first_near=int(gaps[0])<=3,
                          three_exact=int(gaps.min())==0,three_near=int(gaps.min())<=3)
                else:
                    for cut in (.9,.95,.975):
                        pred=r['old']
                        if len(first)==3:
                            if prob>=cut and all(long[order[:3]]):pred='S'
                            elif prob<=1-cut and not any(long[order[:3]]):pred='C'
                        old=r['aligned'] and r['old']==r['expected'];new=r['aligned'] and pred==r['expected']
                        scores[kind+'/'+str(cut)].update(n=1,before=old,strict=new,gain=new and not old,loss=old and not new)
                result[kind+'/'+name]=dict(first=first.tolist(),long=prob)
        results[n]=result
    (OUT/'同一预算的摆动起点排序与自动DL.json').write_text(json.dumps(dict(counts=scores,rows=results),ensure_ascii=False,indent=1))
    print({k:dict(v) for k,v in scores.items()})
if __name__=='__main__':
    with threadpool_limits(limits=1):main()
