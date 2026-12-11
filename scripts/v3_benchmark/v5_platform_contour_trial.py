"""A/B boundaries on fixed market-only structure hypotheses, with source-disjoint fits."""
import argparse
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from scipy.signal import find_peaks
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from evaluate_v3_frozen import read, save, fingerprint, LABELS
from v3_entry_events import gated
from v5_parent_trial import opportunity


def measure(bars, start, end, side):
    # The observation itself cannot define an earlier test or alter the level.
    stop = min(end+1,len(bars)-1)
    sign=1 if side=='long' else -1
    o,h,l,c=(sign*np.array([b[k] for b in bars[start:stop]]) for k in
             (('Open','High','Low','Close') if sign==1 else ('Open','Low','High','Close')))
    if len(c)<9:
        return None
    unit=max(float(np.median(h-l)),1e-8)
    span=max(float(np.quantile(h,.90)-np.quantile(l,.10)),unit)
    peaks=find_peaks(h,prominence=unit,distance=3)[0]
    # Prefer repeatedly tested upper levels near the right side of the structure.
    levels=np.unique(h[peaks][h[peaks]>=np.quantile(h,.65)])
    anchor=float(np.median(c[-4:]))
    def strength(value):
        visits=peaks[abs(h[peaks]-value)<=unit*.55]
        return (len(visits),-abs(value-anchor),value)
    level=max(levels,key=strength) if len(levels) else float(np.quantile(h,.9))
    visits=peaks[abs(h[peaks]-level)<=unit*.55]
    gaps=np.diff(visits)
    depths=[(level-min(l[a:b+1]))/span for a,b in zip(visits,visits[1:])]
    crossed=np.flatnonzero(((o<level-unit*.25)&(c>level+unit*.25)) |
                           ((c<level-unit*.25)&(o>level+unit*.25)))
    recent_cross=int(crossed[-1]) if len(crossed) else -1
    pt=[len(visits),len(crossed),sum(visits>recent_cross),float(np.median(gaps)) if gaps.size else 0,
        np.min(depths) if depths else 0,np.median(depths) if depths else 0,
        (level-anchor)/span,(len(c)-recent_cross)/len(c),len(c)/90]
    thirds=np.array_split(c,3)
    med=[float(np.median(t)) for t in thirds]
    ranges=[float(np.ptp(np.quantile(t,[.1,.9]))/span) for t in thirds]
    steps=np.diff(c)
    right=c[len(c)//2:]
    swings=find_peaks(right,prominence=unit,distance=2)[0]
    turns=find_peaks(-right,prominence=unit,distance=2)[0]
    right_edges=np.sort(np.r_[swings,turns])
    legs=abs(np.diff(right[right_edges]))/span
    lk=[*ranges,(med[2]-med[0])/span,(med[2]-med[1])/span,
        len(right_edges)/len(right),max(abs(steps))/span,
        max(legs) if len(legs) else 0,np.median(legs) if len(legs) else 0,
        (float(np.median(right))-min(l))/span,(level-anchor)/span]
    return {'pt':pt,'lk':lk}


def fit(examples,dim,train_ids):
    rows=[(facts[dim],target) for n,facts,target in examples[dim] if n in train_ids and target in ('A','B') and facts]
    if {y for _,y in rows}!={'A','B'}:
        return None
    model=make_pipeline(StandardScaler(),LogisticRegression(C=.25,class_weight='balanced',max_iter=500,random_state=711))
    return model.fit(*zip(*rows))


def run(source,study,base,out):
    manifest=read(study/'manifest.json')
    cells=read(study/'full-visits-cells.json')
    datasets=read(source/'读图行情.json')
    cache={}
    predictions={}
    for r in manifest:
        n=r['n']; item=read(base/'predictions'/f'{n:03}.json'); ds=datasets[str(n)]
        assert fingerprint(ds)==item['input_sha']==r['sha']
        predictions[n]=item
        for key,pred in item['scores'].items():
            bars=ds['bars'][:pred['at']+1]
            assert fingerprint({**ds,'bars':bars,'cutoff':bars[-1]['time']})==pred['sha']
            window=pred['a']['window']
            cache[n,key]=measure(bars,window['start'],window['end'],pred['side']) if window else None
    examples=defaultdict(list)
    for c in cells:
        key=f"{c['at']}_{c['side']}"
        assert predictions[c['n']]['scores'][key]['sha']==c['input_sha']
        examples[c['dim']].append((c['n'],cache[c['n'],key],c['reference']))
    events=read(study/'learned-events.json')
    folds=defaultdict(list)
    for r in manifest:
        profile=events[str(r['n'])]['profile']
        folds[profile].append(r)
    for name,test in folds.items():
        clusters=set(read(study/'profiles-visits'/(name+'.json'))['train_clusters'])
        train_ids={r['n'] for r in manifest if r['split']=='development' and r['cluster'] in clusters}
        assert not clusters.intersection(r['cluster'] for r in test)
        models={d:fit(examples,d,train_ids) for d in ('pt','lk')}
        for r in test:
            n=r['n'];item=predictions[n];ds=datasets[str(n)]
            for key,pred in item['scores'].items():
                facts=cache[n,key]; change={}
                for d,model in models.items():
                    if facts and model and pred['raw'][d] in ('A','B'):
                        change[d]=model.predict([facts[d]])[0]
                for arm,dims in [('base',()),('pt',('pt',)),('lk',('lk',)),('both',('pt','lk'))]:
                    raw={**pred['raw'],**{d:change[d] for d in dims if d in change}}
                    pred[arm]={'grades':gated(raw)}
            origin=item['origins']['old'];entry=item['scores'][f'{origin[0]}_{origin[1]}']
            save(out/'predictions'/f'{n:03}.json',dict(sha=r['sha'],origin=origin,profile=name,
                horizons={a:opportunity(entry,a,ds,origin) for a in ('base','pt','lk','both')},
                results={k:{a:v[a]['grades'] for a in ('base','pt','lk','both')} for k,v in item['scores'].items()}))
    report={}
    for arm in ('base','pt','lk','both'):
        dims=Counter();strict=0;conf=Counter();source_scores=defaultdict(Counter);changes=Counter()
        records={r['n']:read(out/'predictions'/f"{r['n']:03}.json") for r in manifest}
        by_id={r['n']:r for r in manifest}
        for c in cells:
            n=c['n'];v=records[n];key=f"{c['at']}_{c['side']}";d=c['dim']
            correct=v['results'][key][arm][d]==c['reference']
            was_correct=v['results'][key]['base'][d]==c['reference']
            changes['corrected']+=correct and not was_correct
            changes['regressed']+=was_correct and not correct
            dims[d]+=correct
            strict+=correct and v['origin'][:2]==[c['at'],c['side']]
            src=source_scores[by_id[n]['cluster']]
            src['given']+=correct;src['cells']+=1
        for r in manifest:
            pred=records[r['n']]['horizons'][arm];gt=r['group']
            conf[gt+' → '+pred]+=1
            src=source_scores[r['cluster']]; src['opportunity']+=pred==gt; src['cases']+=1
        score=dict(horizon=sum(s['opportunity'] for s in source_scores.values()),given=sum(dims.values()),strict=strict,
            dimensions=dims,changes=changes,confusion=conf,by_source=source_scores)
        report[arm]=score
        print(arm,score['horizon'],score['given'],strict,dict(changes),flush=True)
    save(out/'score.json',report)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    for arg in ('source','study','base','out'):
        parser.add_argument(arg,type=Path)
    args=parser.parse_args()
    run(args.source,args.study,args.base,args.out)
