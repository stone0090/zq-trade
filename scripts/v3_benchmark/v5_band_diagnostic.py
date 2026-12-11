"""Attribution experiment. Oracle windows and prices must never feed live predictions."""
import argparse
from collections import Counter,defaultdict
from pathlib import Path

import numpy as np
from scipy.signal import find_peaks
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from evaluate_v3_frozen import read,save,fingerprint


def auto_band(rows):
    high=np.array([r['High'] for r in rows]);low=np.array([r['Low'] for r in rows])
    unit=max(float(np.median(high-low)),1e-8)
    peaks=find_peaks(high,prominence=unit,distance=3)[0]
    tops=high[peaks][high[peaks]>=np.quantile(high,.65)]
    if not len(tops):
        level=np.quantile(high,.9)
        return level-unit*.25,level+unit*.25
    level=max(tops,key=lambda v:(sum(abs(tops-v)<=.55*unit),-abs(v-rows[-1]['Close'])))
    matching=tops[abs(tops-level)<=.55*unit]
    return min(matching)-.1*unit,max(matching)+.1*unit


def reaction_facts(rows,band):
    o,h,l,c=(np.array([r[k] for r in rows]) for k in ('Open','High','Low','Close'))
    unit=max(float(np.median(h-l)),1e-8)
    lo,hi=band;mid=(hi+lo)/2
    crosses=np.flatnonzero(((o<lo)&(c>hi))|((o>hi)&(c<lo)))
    gaps=np.sum(((c[:-1]<lo)&(o[1:]>hi))|((c[:-1]>hi)&(o[1:]<lo)))
    groups=[]
    touches=(h>=lo)&(l<=hi)
    for i in np.flatnonzero(touches):
        if groups and not np.any(h[groups[-1][-1]+1:i]<lo-unit):
            groups[-1].append(i)
        else:
            groups.append([i])
    visits=[max(g,key=lambda i:h[i]) for g in groups]
    peak_disp=[(h[i]-mid)/unit for i in visits]
    depth=[(lo-min(l[a:b+1]))/unit for a,b in zip(visits,visits[1:])]
    after=int(crosses[-1]) if len(crosses) else -1
    post=sum(g[0]>after for g in groups)
    consecutive=[len(g) for g in groups]
    return [len(visits),post,len(crosses),gaps,(hi-lo)/unit,
            np.median(depth) if depth else 0,min(depth) if depth else 0,
            np.median(np.diff(visits)) if len(visits)>1 else 0,
            np.std(peak_disp) if peak_disp else 0,
            sum(v>1 for v in peak_disp),sum((c>hi)&(l<=hi))/len(c),
            np.median(consecutive) if consecutive else 0,
            (c[-1]-mid)/unit,(len(c)-1-after)/len(c)]


def run(study,source,base,directory,out):
    ref={r['n']:r for r in read(directory/'开发父窗监督.json')}
    cells={c['n']:c for c in read(study/'full-visits-cells.json') if c['dim']=='pt'}
    ds=read(source/'读图行情.json')
    samples=[]; excluded={}
    for line in (directory/'明确目标价带.txt').read_text().splitlines():
        if not line or line.startswith('#'):continue
        number,a,b=line.split();n=int(number); r=ref[n]; cell=cells[n]
        note=read(source/f'{n:03}_逐维精读.json')
        assert fingerprint(note)==r['annotation_sha'] and a in note['pt_note'] and b in note['pt_note']
        if cell['input_sha']!=r['sha'] or cell['side']!='long':
            excluded[n]='评级入口不同';continue
        if n==173:
            excluded[n]='备注有K468后续，超过K464';continue
        v=read(base/'predictions'/f'{n:03}.json')['scores'][f"{r['at']}_long"]
        window=v['a']['window']
        if not window:
            excluded[n]='原窗缺失，不能作同样本三臂比较';continue
        bars=ds[str(n)]['bars']
        actual=bars[r['start']:min(r['end']+1,r['at'])]
        auto=bars[window['start']:min(window['end']+1,r['at'])]
        record=dict(n=n,cluster=r['cluster'],y=cell['reference'],prior=cell['candidate'],
            prefix_sha=r['sha'],explicit_price=[float(a),float(b)])
        for mode,rows,band in [('自动窗及带',auto,auto_band(auto)),('原判窗自动带',actual,auto_band(actual)),
                               ('原判窗及带',actual,(float(a),float(b)))]:
            record[mode]=list(map(float,reaction_facts(rows,band)))
        samples.append(record)
    profiles={f.stem:set(read(f)['train_clusters']) for f in (study/'profiles-visits').glob('*.json')}
    events=read(study/'learned-events.json');stats=defaultdict(Counter);per=[]
    for r in samples:
        train=profiles[events[str(r['n'])]['profile']]
        assert r['cluster'] not in train
        tr=[s for s in samples if s['cluster'] in train and s['y'] in ('A','B')]
        answers={'恒A':'A','已有折外':r['prior']}
        for key in ('自动窗及带','原判窗自动带','原判窗及带'):
            mdl=make_pipeline(StandardScaler(),LogisticRegression(C=.25,class_weight='balanced',max_iter=500))
            mdl.fit([s[key] for s in tr],[s['y'] for s in tr])
            answers[key]=str(mdl.predict([r[key]])[0])
        per.append(dict(**r,answers=answers))
        for mode,ans in answers.items():
            stats[mode]['n']+=1
            stats[mode]['correct']+=ans==r['y']
            stats[mode][r['y']+' → '+ans]+=1
    save(out/'output.json',dict(considered=len(samples)+len(excluded),excluded=excluded,rows=per,stats=stats))
    print(len(samples),Counter(s['y'] for s in samples),{k:(v['correct'],v['B → B']) for k,v in stats.items()},flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    for arg in ('study','source','base','directory','out'):parser.add_argument(arg,type=Path)
    args=parser.parse_args();run(args.study,args.source,args.base,args.directory,args.out)
