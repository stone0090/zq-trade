from collections import Counter,defaultdict
from functools import lru_cache
import json
import numpy as np
from sklearn.ensemble import ExtraTreesClassifier
from 研究范围 import H,OUT,MARKET,STUDY,scope,Context,digest
from 同区往返的源外技术验证 import read,measure_entry


def path(bars,side,end,amount):
    sg=1 if side=='long' else -1
    cs=np.array([sg*b['Close'] for b in bars[:end+1]])
    hs=np.array([b['High'] for b in bars[:end+1]]);ls=np.array([b['Low'] for b in bars[:end+1]])
    prev=np.r_[cs[0],cs[:-1]]*sg
    tr=np.maximum(hs-ls,np.maximum(abs(hs-prev),abs(ls-prev)))
    unit=max(np.median(tr[-32:]),np.finfo(float).eps*max(1,abs(cs[-1])))
    prices=(cs-cs[-1])/unit
    turn=[];moving=0;high=low=0
    for i,value in enumerate(prices):
        if moving>=0:
            if value>=prices[high]:high=i
            if prices[high]-value>=amount:
                turn.append((high,i,1,prices[high]));moving=-1;low=i;continue
        if moving<=0:
            if value<=prices[low]:low=i
            if value-prices[low]>=amount:
                turn.append((low,i,-1,prices[low]));moving=1;high=i
    return prices,turn


def feature(record,q):
    prices,turn=record;end=len(prices)-1
    if q<0 or q>end:return None
    near=prices[q]
    x=[]
    for side in (1,-1):
        piv=[p for p in turn if p[2]==side]
        before=[p for p in piv if p[0]<q]
        after=[p for p in piv if p[0]>=q]
        # A test position compared with actual, already confirmed turns in the latest structure.
        tail=after[-3:];target=np.median([p[3] for p in tail]) if tail else prices[end]
        for items in [before[-3:],after[:3],tail]:
            vals=[p[3]-target for p in items];x.append(len(items))
            x.extend([np.min(vals),np.median(vals),np.max(vals)] if vals else [0,0,0])
            x.append(vals[-1]-vals[0] if vals else 0)
        x.extend([near-target,prices[end]-near,
                  min((abs(p[3]-target) for p in before[-6:]),default=0)])
    for a,b in ((max(0,q-48),q),(q,min(end,q+48)),(q,end)):
        ps=[p for p in turn if a<=p[0]<=b]
        diff=np.diff(prices[a:b+1]);net=prices[b]-prices[a]
        x.extend([len(ps)/max(1,b-a),net/max(1.,sum(abs(diff))),np.ptp(prices[a:b+1])])
        if len(ps)>=2:
            changes=np.diff([p[3] for p in ps]);x.extend([np.mean(abs(changes)),np.median(abs(changes))])
        else:x.extend([0.,0.])
    return np.sign(x)*np.log1p(np.abs(x))


def main(expanded=False, compare=False):
    meta=scope('development');data=read(MARKET);old=read(H/'九十根边界反收后完整180例.json')
    refs={r['n']:r for r in read(STUDY/'full-visits-cells.json') if r['dim']=='dl'}
    marks=defaultdict(list)
    for r in read(H.parent/'DL以已有父窗排序选同段比较点/先筛位置的66对首选.json')['rows']:marks[r['n']].append(r)
    annotated=defaultdict(list)
    if compare:
        for item in read(OUT/'开发归属证据与原句.json')['probes']:
            annotated[item['n']].append(item)
    output={};totals=defaultdict(Counter)
    for amount in (1.5,2.,2.5):
        rows=[]
        for m in meta:
            n=m['n'];k=str(n);ds=data[k];p=old[k];r=refs[n];samples=[];expected=r['reference']=='S'
            assert digest(ds)==m['sha']
            def view(at,s):
                ctx=Context.freeze(ds,at,s);end=at-int(measure_entry(ctx.dataset['bars'],s)['proposal_bars'])
                return path(ctx.dataset['bars'],s,end,amount),end
            given,end=view(r['at'],r['side']);primary=feature(given,end-89)
            if primary is not None:samples.append((primary,expected))
            probes=[]
            for z in marks[n]:
                assert r['input_sha']==z['sha'] and r['side']==z['side']
                f=feature(given,z['start'])
                if f is not None:probes.append((f,z['truth']));samples.append((f,z['truth']))
            additional=[]
            for item in annotated[n]:
                if item['old']:continue
                f=feature(given,item['q'])
                if f is not None:
                    additional.append((f,item['inside']))
                    if expanded:samples.append((f,item['inside']))
            cl=(p['bar'],p['direction'],p['entry_sha'])
            aligned=cl==(r['at'],r['side'],r['input_sha'])
            actual,e=(given,end) if aligned else view(*cl[:2])
            rows.append(dict(m=m,samples=samples,expected=expected,aligned=aligned,probes=probes,additional=additional,
                             auto=feature(actual,e-89),given=primary,grade=p['grades']['dl']))
        @lru_cache(None)
        def head(ids):
            sources=Counter(rows[j]['m']['cluster'] for j in ids);x=[];y=[];weights=[]
            for j in ids:
                z=rows[j];pairs=z['samples']
                for f,label in pairs:
                    x.append(f);y.append(label);weights.append(1/(len(pairs)*sources[z['m']['cluster']]))
            y=np.array(y);weights=np.array(weights)
            for v in (False,True):weights[y==v]*=.5/weights[y==v].sum()
            return ExtraTreesClassifier(n_estimators=100,min_samples_leaf=2,max_features=.75,random_state=181,n_jobs=1).fit(x,y,sample_weight=weights)
        for i,z in enumerate(rows):
            m=z['m'];ids=tuple(j for j,b in enumerate(rows) if b['m']['cluster']!=m['cluster'] and b['m']['symbol']!=m['symbol'])
            f=head(ids)
            def prob(x):return float(f.predict_proba([x])[0,1]) if x is not None else .5
            qa=prob(z['auto']);qg=prob(z['given']);p=z['grade'];yes=z['expected']
            st=totals[f'{amount}/given'];st.update(n=1,correct=(qg>=.5)==yes)
            for x,target in z['probes']:
                st=totals[f'{amount}/probe/{target}'];st.update(n=1,correct=(prob(x)>=.5)==target)
            for x,target in z['additional']:
                st=totals[f'{amount}/additional/{target}'];st.update(n=1,correct=(prob(x)>=.5)==target)
            for cut in (.90,.95,.975):
                g='S' if qa>=cut else 'C' if qa<=1-cut else p
                before=z['aligned'] and (p=='S')==yes;after=z['aligned'] and (g=='S')==yes
                totals[f'{amount}/{cut}'].update(n=1,before=before,after=after,gain=after and not before,loss=before and not after)
            output.setdefault(m['n'],{})[amount]=dict(auto=qa,given=qg)
    destination='已完成摆动的源外实测.json' if not compare else ('扩大原注监督后的单因素实测.json' if expanded else '原监督对新增归属题的实测.json')
    (OUT/destination).write_text(json.dumps(dict(counts=totals,rows=output),ensure_ascii=False,indent=1))
    print({k:dict(v) for k,v in totals.items() if k.startswith('2.0/')})
if __name__=='__main__':
    import sys
    main('--expanded' in sys.argv,'--compare' in sys.argv)
