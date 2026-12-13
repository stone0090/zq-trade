"""Learn DL at a supplied prefix; separately rank an unchanged clock menu."""
from collections import Counter
from functools import lru_cache
import json
import sys
import numpy as np
from sklearn.ensemble import ExtraTreesClassifier
from threadpoolctl import threadpool_limits
from 研究范围 import H,OUT,MARKET,STUDY,scope,Context,digest
sys.path.insert(0,str(H))
from 独立核跨九十根同价试探到当前收线 import measure_entry


def read(path):
    return json.loads(path.read_text())


def facts(bars, side, window):
    sign = 1 if side=='long' else -1
    end = len(bars)-int(measure_entry(bars,side)['proposal_bars'])
    region = bars[max(0,end-90):end]
    if not region:
        raise ValueError('Empty prelaunch window')
    c=np.array([sign*z['Close'] for z in region]);o=np.array([sign*z['Open'] for z in region])
    highs=np.array([sign*z['High' if sign==1 else 'Low'] for z in region])
    lows=np.array([sign*z['Low' if sign==1 else 'High'] for z in region])
    recent=c[-window:]; anchors=np.quantile(recent,[.1,.3,.5,.7,.9])
    width=max(np.ptp(anchors),np.median(highs-lows),np.finfo(float).eps)
    center=anchors[2]
    result=[]
    for ids in np.array_split(np.arange(len(c)),3):
        if not len(ids):raise ValueError('Insufficient history')
        x=c[ids]
        result.extend((np.quantile(x,[.1,.5,.9])-center)/width)
        for level in anchors:
            above=x>level
            touch=(lows[ids]<=level)&(highs[ids]>=level)
            result.extend((above.mean(),touch.mean(),np.sum(above[1:]!=above[:-1])/len(ids),
                           np.sum(touch & ~np.r_[False,touch[:-1]])/len(ids)))
        travel=np.sum(abs(np.diff(x)))
        result.extend(((x[-1]-x[0])/max(travel,width*1e-9),np.mean(abs(x-o[ids]))/width))
    return result


def train(x,y,w):
    head=ExtraTreesClassifier(n_estimators=128,max_features=.75,min_samples_leaf=3,
                              class_weight=None,n_jobs=1,random_state=27)
    return head.fit(x,y,sample_weight=w)


def weights(groups):
    counts=Counter(groups)
    return [1/counts[s] for s in groups]


def main():
    meta=scope('development')
    ids={str(m['n']) for m in meta}
    markets={k:v for k,v in read(MARKET).items() if k in ids}
    prior={k:v for k,v in read(H/'九十根边界反收后完整180例.json').items() if k in ids}
    docs={k:v for k,v in read(H.parent/'当前定位覆盖与排序复核/sealed_market_choices.json').items() if k in ids}
    refs={str(c['n']):c for c in read(STUDY/'full-visits-cells.json') if c['dim']=='dl' and str(c['n']) in ids}
    # Fit only on known GT prefixes. Evaluate on the market-selected inputs.
    rows=[];windows=(24,30,36)
    for m in meta:
        k=str(m['n']);ds=markets[k];assert digest(ds)==m['sha']==docs[k]['market_sha']
        p=prior[k];r=refs[k];target=(r['at'],r['side']);auto=(p['bar'],p['direction'])
        coords=[tuple(c[:2]) for c in docs[k]['coords']];points=set(coords)|{auto,target}
        assert digest(Context.freeze(ds,*auto).dataset)==p['entry_sha']
        assert digest(Context.freeze(ds,*target).dataset)==r['input_sha']
        observed={pt:{w:facts(ds['bars'][:pt[0]+1],pt[1],w) for w in windows} for pt in points}
        # The only inherited rank feature is the frozen market locator probability.
        native=docs[k]['probabilities']
        assert len(native)==len(coords)
        candidates=list(dict.fromkeys(coords+[auto]))
        probs=dict(zip(coords,native))
        rows.append(dict(k=k,src=m['cluster'],symbol=m['symbol'],expected=r['reference'],
            target=target,auto=auto,grade=p['grades']['dl'],observed=observed,coords=candidates,
            prob={c:float(probs.get(c,0)) for c in candidates}))
    def xloc(row,pt,w):
        return [row['prob'][pt],*row['observed'][pt][w]]
    @lru_cache(None)
    def heads(indices,w):
        train_rows=[rows[i] for i in indices]
        g=train([r['observed'][r['target']][w] for r in train_rows],
                [r['expected']=='S' for r in train_rows],weights([r['src'] for r in train_rows]))
        xs=[];ys=[];ws=[]
        for r,weight in zip(train_rows,weights([r['src'] for r in train_rows])):
            # A case lacking a positive in the true inference menu provides no ranking pair.
            if r['target'] not in r['coords'] or len(r['coords'])<2:continue
            for c in r['coords']:
                xs.append(xloc(r,c,w));ys.append(c==r['target']);ws.append(weight if c==r['target'] else weight/(len(r['coords'])-1))
        return g,train(xs,ys,ws)
    results={};counts={}
    for i,r in enumerate(rows):
        indices=tuple(j for j,b in enumerate(rows) if b['src']!=r['src'] and b['symbol']!=r['symbol'])
        results[r['k']]={}
        for w in windows:
            grade,loc=heads(indices,w)
            gt,at=r['target'],r['auto']
            pr=grade.predict_proba([r['observed'][p][w] for p in (gt,at)])[:,1]
            scores=loc.predict_proba([xloc(r,c,w) for c in r['coords']])[:,1]
            best=r['coords'][int(np.argmax(scores))]
            for lim in (.8,.85,.9):
                arm=f'{w}/{lim}';st=counts.setdefault(arm,Counter())
                p=float(pr[1]);new='S' if p>=lim else 'C' if p<=1-lim else r['grade']
                j=best if scores.max()>=lim else at
                old=(at==gt and r['grade']==r['expected']);after=at==gt and new==r['expected']
                st.update(n=1,old=old,grade=after,gain=after and not old,loss=old and not after,
                          entry_before=at==gt,entry_after=j==gt,entry_gain=j==gt and at!=gt,entry_loss=j!=gt and at==gt)
                results[r['k']][arm]=dict(grade=new,p=p,p_given=float(pr[0]),point=j,score=float(scores.max()))
    result=dict(source='development',counts=counts,rows=results)
    (OUT/'同区往返两项单因素开发回执.json').write_text(json.dumps(result,ensure_ascii=False,indent=1))
    print({a:dict(s) for a,s in counts.items()})
if __name__=='__main__':
    with threadpool_limits(limits=1):main()
