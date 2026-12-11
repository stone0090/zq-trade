"""Nested source-disjoint selection of an active resistance band. Long-only research arm."""
import argparse
from collections import Counter,defaultdict
from pathlib import Path

import numpy as np
from scipy.signal import find_peaks
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from evaluate_v3_frozen import read,save,fingerprint
from v3_entry_events import gated
from v5_band_diagnostic import auto_band,reaction_facts
from v5_parent_trial import opportunity


def candidates(rows,observed):
    c,h,l=(np.array([b[k] for b in rows]) for k in ('Close','High','Low'))
    unit=max(float(np.median(h-l)),1e-8); width=max(float(np.quantile(h,.9)-np.quantile(l,.1)),unit)
    peaks=find_peaks(h,prominence=unit*.65,distance=3)[0]
    peaks=peaks[h[peaks]>=np.quantile(h,.60)]
    pool=[auto_band(rows)]
    for high in np.sort(h[peaks])[::-1]:
        near=h[peaks][abs(h[peaks]-high)<=unit*.35]
        band=float(min(near)-.08*unit),float(max(near)+.08*unit)
        if all(abs(np.mean(b)-np.mean(band))>unit*.35 for b in pool):
            pool.append(band)
    features=[];reactions=[]
    for lo,hi in pool:
        level=(lo+hi)/2; facts=reaction_facts(rows,(lo,hi))
        reactions.append(facts)
        features.append([*facts,(level-observed['Open'])/unit,(level-observed['Close'])/unit,
             (level-np.quantile(h,.90))/unit,(level-c[-1])/width,np.mean(c>level),
             np.mean(c[-12:]>level),np.mean(abs(h[peaks]-level)<=unit*.5) if len(peaks) else 0])
    return dict(pool=pool,x=np.array(features),facts=np.array(reactions),unit=unit)


def model(x,y,weights=None):
    if len(set(y))!=2:return None
    fitted=make_pipeline(StandardScaler(),LogisticRegression(C=.2,max_iter=500,random_state=711))
    return fitted.fit(x,y,logisticregression__sample_weight=weights)


def run(study,source,base,directory,out):
    manifest=read(study/'manifest.json');by_id={r['n']:r for r in manifest}
    datasets=read(source/'读图行情.json');events=read(study/'learned-events.json')
    eligible=read(directory/'价带错因诊断/output.json')['rows']
    refs={r['n']:r for r in eligible}
    cells=read(study/'full-visits-cells.json')
    pt={c['n']:c for c in cells if c['dim']=='pt'}
    precalc={};cases={};keys={}
    for r in manifest:
        n=r['n'];ds=datasets[str(n)];case=read(base/'predictions'/f'{n:03}.json')
        assert case['input_sha']==fingerprint(ds)==r['sha']
        cases[n]=case
        for k,v in case['scores'].items():
            w=v['a']['window'];at=v['at']
            if v['side']!='long' or not w:continue
            rows=ds['bars'][w['start']:min(w['end']+1,at)]
            if len(rows)>=9:precalc[n,k]=candidates(rows,ds['bars'][at])
        if n in pt:
            c=pt[n];key=f"{c['at']}_{c['side']}";keys[n]=key
            assert case['scores'][key]['sha']==c['input_sha']
    def band_target(info,r):
        lo,hi=r['explicit_price']
        return np.array([lo<=np.mean(b)<=hi for b in info['pool']])
    def fit_ranker(train):
        x=[];y=[];weights=[]
        for n in train:
            info=precalc.get((n,keys.get(n)))
            if n not in refs or not info:continue
            truth=band_target(info,refs[n])
            # No labeled member means this case can't teach an arbitrary nearest candidate.
            if not any(truth) or all(truth):continue
            x.extend(info['x']);y.extend(truth)
            weights.extend(np.where(truth,.5/sum(truth),.5/sum(~truth)))
        return model(x,y,weights)
    def selected(info,ranker,arm):
        return int(np.argmax(ranker.predict_proba(info['x'])[:,1])) if ranker and arm=='rank' else 0
    scopes=defaultdict(list)
    for r in manifest:scopes[events[str(r['n'])]['profile']].append(r['n'])
    results={};boundaries=[]
    for name,test in scopes.items():
        clusters=set(read(study/'profiles-visits'/(name+'.json'))['train_clusters'])
        train=[n for n,r in by_id.items() if r['cluster'] in clusters and r['split']=='development']
        assert not clusters.intersection(by_id[n]['cluster'] for n in test)
        outer=fit_ranker(train)
        # Price predictions that feed the downstream model never use their own source.
        inner={g:fit_ranker([n for n in train if by_id[n]['cluster']!=g]) for g in clusters}
        models={}
        for arm in ('plain','rank'):
            x=[];y=[]
            for n in train:
                c=pt.get(n);info=precalc.get((n,keys.get(n)))
                if not info or not c or c['reference'] not in ('A','B'):continue
                j=selected(info,inner[by_id[n]['cluster']],arm)
                x.append(info['facts'][j]);y.append(c['reference'])
            models[arm]=model(x,y)
        for n in test:
            case=cases[n];ds=datasets[str(n)];rows={}
            for k,v in case['scores'].items():
                info=precalc.get((n,k));rec={}
                indices={a:selected(info,outer,a) for a in models} if info else {}
                for arm,clf in models.items():
                    raw=dict(v['raw'])
                    if info and clf and raw['pt'] in ('A','B'):
                        raw['pt']=str(clf.predict(info['facts'][indices[arm]:indices[arm]+1])[0])
                    rec[arm]={'grades':gated(raw),'band':info['pool'][indices[arm]] if info else None}
                rows[k]=rec
                if n in refs and k==keys[n] and info:
                    ok=band_target(info,refs[n])
                    boundaries.append(dict(n=n,pool_count=len(ok),included=bool(any(ok)),
                        prior=bool(ok[indices['plain']]),rank=bool(ok[indices['rank']])))
            origin=case['origins']['old'];key=f'{origin[0]}_{origin[1]}'
            horizons={a:opportunity(rows[key],a,ds,origin) for a in models}
            results[n]=dict(input_sha=case['input_sha'],profile=name,rows=rows,horizon=horizons)
            save(out/'predictions'/f'{n:03}.json',results[n])
    scores={}
    for arm in ('plain','rank'):
        count=Counter()
        for n,v in results.items():
            count['horizon']+=v['horizon'][arm]==by_id[n]['group']
        for c in cells:
            n=c['n'];k=f"{c['at']}_{c['side']}";d=c['dim']
            correct=results[n]['rows'][k][arm]['grades'][d]==c['reference']
            was_correct=cases[n]['scores'][k]['prior'][d]==c['reference']
            count['given']+=correct;count['strict']+=correct and events[str(n)]['event'][:2]==[c['at'],c['side']]
            count['corrected']+=correct and not was_correct;count['regressed']+=was_correct and not correct
        scores[arm]=count
    diag={k:sum(r[k] for r in boundaries) for k in ('included','prior','rank')}
    save(out/'score.json',dict(scores=scores,band_count=len(boundaries),band_hits=diag,band_cases=boundaries))
    print(scores,len(boundaries),diag,flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    for arg in ('study','source','base','directory','out'):parser.add_argument(arg,type=Path)
    args=parser.parse_args();run(args.study,args.source,args.base,args.directory,args.out)
