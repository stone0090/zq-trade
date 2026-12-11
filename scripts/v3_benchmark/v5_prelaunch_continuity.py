"""Check if the last reaction at the former edge survived until the launch."""
import argparse
from collections import Counter,defaultdict
from pathlib import Path

import numpy as np

from evaluate_v3_frozen import read,save,LABELS,fingerprint
from v3_entry_events import measure_entry
from v5_attention_confidence import train,choices
from v5_observation_path import evidence
from v5_onset_rank import arrays


def sequence(bars,at,side):
    o,h,l,c=arrays(bars,side)
    first=at+1-int(measure_entry(bars[:at+1],side)['proposal_bars'])
    hi=first-8;lo=max(0,hi-96)
    if hi-lo<8:raise ValueError('insufficient pre-launch bars')
    unit=max(float(np.median(h[lo:hi]-l[lo:hi])),1e-7)
    edge=float(np.quantile(h[lo:hi],.90))
    last=c[first-8:first]
    peak=int(np.argmax(h[first-8:first]))+first-8
    touch=np.flatnonzero(h[first-8:first]>=edge-.35*unit)
    pos=first-8+int(touch[-1]) if len(touch) else peak
    advance=abs(c[at]-c[max(0,first-4)])
    return [(edge-c[first-1])/unit, (c[first-1]-c[peak])/unit, (h[peak]-c[first-1])/unit,
            (c[first-1]-c[pos])/unit, first-pos-1, np.mean(last>=edge-unit*.5),
            (np.median(last[-3:])-np.median(last[:3]))/unit,
            (o[first]-c[first-1])/unit,(c[at]-c[at-1])/max(unit,advance),
            (c[at]-edge)/unit, (c[-1]-edge)/unit,
            np.mean(c[first:at+1]>edge), (c[-1]-c[at])/unit]


def run(study,source,trial):
    cases=read(study/'manifest.json')
    clock={c['n']:c for c in read(study/'full-visits-cells.json') if c['dim']=='dl'}
    sources=read(trial/'DL九十根单路回放/predictions.json')
    ds=read(source/'读图行情.json')
    data={};joints={}
    for m in cases:
        n=m['n']; c=clock[n];s=sources[str(n)];bars=ds[str(n)]['bars']
        assert fingerprint(ds[str(n)])==m['sha']==s['source_sha']
        j=read(trial/f'前置修正组合回放/predictions/{n:03}.json');joints[n]=j
        for when,at,side in [('given',c['at'],c['side']),('auto',s['bar'],s['direction'])]:
            origin=evidence(bars,at,side)
            data[n,when]=(origin,origin+sequence(bars,at,side))
    metrics=defaultdict(Counter);out=[]
    hard={r['n'] for r in read(trial/'完整性与分层.json')['cases'] if r['hard']}
    for profile in sorted({r['profile'] for r in sources.values()}):
        groups=set(read(study/f'profiles-visits/{profile}.json')['train_clusters'])
        train_cases=[m for m in cases if m['split']=='development' and m['cluster'] in groups]
        heads=[train([dict(given=data[m['n'],'given'][arm],truth=m['group']) for m in train_cases]) for arm in (0,1)]
        for m in cases:
            n=m['n'];s=sources[str(n)];j=joints[n]
            if s['profile']!=profile:continue
            assert m['cluster'] not in groups
            x=data[n,'auto'];g=s['grades'];permitted=g['dl']=='S' and g['sf'] in ('1st','2nd') and all(g[k] in ('A','B','S') for k in ('pt','lk'))
            for arm,keep,pace in [('control',0,0),('retention',1,0),('both',1,1)]:
                # Keep and pace heads can differ in feature size; evaluate separately.
                att=float(heads[keep][0].predict_proba([x[keep]])[0,list(heads[keep][0].classes_).index(True)])
                two=float(heads[pace][1].predict_proba([x[pace]])[0,list(heads[pace][1].classes_).index(True)])
                if att<.5:proposed,conf=LABELS['other'],1-att
                else:proposed,conf=LABELS['fortnight'] if two>.5 else LABELS['week'],att*max(two,1-two)
                horizon=j['v3']
                if permitted and conf>=j['threshold']:
                    horizon=proposed
                    if horizon==LABELS['week'] and 'B' in (g['pt'],g['lk']):horizon=LABELS['fortnight']
                if arm=='control':
                    assert horizon==s['horizon'] and abs(conf-j['confidence'])<1e-6
                row=dict(n=n,arm=arm,profile=profile,sha=s['source_sha'],at=s['bar'],side=s['direction'],
                         probability=att,pace_probability=two,horizon=horizon,ref=m['group'])
                out.append(row)
                scopes=['all',m['split']]+(['hard'] if n in hard else [])+(['outside_pair'] if n not in (95,96) else [])
                for scope in scopes:
                    metrics[arm+'/'+scope].update(cases=1,exact=int(horizon==m['group']),
                        missed=int(horizon==LABELS['other']!=m['group']),false=int(m['group']==LABELS['other']!=horizon),
                        corrected=int(horizon==m['group']!=s['horizon']),regressed=int(horizon!=m['group']==s['horizon']))
    save(trial/'末根同条件配对/因果回放.json',dict(metrics=metrics,rows=out))
    for arm in ('control','retention','both'):print(arm,metrics[arm+'/all'],metrics[arm+'/validation'])


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ('study','source','trial'):p.add_argument(k,type=Path)
    run(**vars(p.parse_args()))
