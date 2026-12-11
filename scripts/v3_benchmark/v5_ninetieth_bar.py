"""Test evidence of a structural break at the minimum-length boundary, at a fixed closed bar."""
import argparse
from collections import Counter,defaultdict
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from evaluate_v3_frozen import fingerprint,read,save,LABELS
from v3_entry_events import measure_entry,gated
from v5_onset_rank import arrays,descriptors


def at_boundary(bars,side):
    data=arrays(bars,side)
    o,h,l,c=data
    end=len(c)-1-int(measure_entry(bars,side)['proposal_bars'])
    begin=end-89
    if begin<24:
        return None
    x=descriptors(data,begin,end).tolist()
    unit=max(float(np.median(h[begin:end+1]-l[begin:end+1])),1e-8)
    for length in (6,16,32):
        before=c[begin-length:begin]
        during=c[begin:begin+length]
        tail=c[end-length+1:end+1]
        low,high=np.quantile(tail,[.1,.9])
        lo,hi=np.quantile(during,[.1,.9])
        x.extend([(np.median(tail)-np.median(during))/unit,
                  (np.median(during)-np.median(before))/unit,
                  max(0,min(hi,high)-max(low,lo))/max(high-low,hi-lo,unit),
                  np.mean((during>=low-unit*.5)&(during<=high+unit*.5)),
                  abs(during[-1]-before[0])/max(np.sum(abs(np.diff(np.r_[before,during]))),unit),
                  np.mean((before>=low-unit*.5)&(before<=high+unit*.5))])
    outer=c[max(0,begin-90):begin]
    tail=c[begin:end+1]
    for q in (.15,.5,.85):
        level=np.quantile(tail,q)
        x.extend([np.mean(abs(outer-level)<=unit),np.mean(abs(tail[:20]-level)<=unit),
                  np.mean(abs(tail[-20:]-level)<=unit)])
    return x


def run(study,source,trial):
    meta={r['n']:r for r in read(study/'manifest.json')}
    cells=read(study/'full-visits-cells.json')
    dl={c['n']:c for c in cells if c['dim']=='dl'}
    market=read(source/'读图行情.json')
    calc={};panels={};out=[];metrics=defaultdict(Counter)
    hard={r['n'] for r in read(trial/'完整性与分层.json')['cases'] if r['hard']}
    for n,m in meta.items():
        ds=market[str(n)]
        j=read(trial/f'前置修正组合回放/predictions/{n:03}.json')
        assert fingerprint(ds)==j['source']==m['sha']
        panels[n]=j
        auto=f"{j['at']}_{j['side']}"
        for key in set(j['given'])|{auto}:
            ix,side=key.split('_'); bars=ds['bars'][:int(ix)+1]
            sha=fingerprint({**ds,'bars':bars,'cutoff':bars[-1]['time']})
            if key==f"{dl[n]['at']}_{dl[n]['side']}":assert sha==dl[n]['input_sha']
            calc[n,key]=at_boundary(bars,side)
    for profile in sorted({j['profile'] for j in panels.values()}):
        train=set(read(study/'profiles-visits'/f'{profile}.json')['train_clusters'])
        samples=[]
        for n,c in dl.items():
            if meta[n]['split']!='development' or meta[n]['cluster'] not in train:continue
            key=f"{c['at']}_{c['side']}";x=calc[n,key]
            if x is not None:samples.append((x,c['reference']=='C'))
        head=make_pipeline(StandardScaler(),LogisticRegression(C=.07,max_iter=500))
        head.fit(*zip(*samples))
        for n,j in panels.items():
            if j['profile']!=profile:continue
            m=meta[n];assert m['cluster'] not in train
            auto=f"{j['at']}_{j['side']}";base={**j['given'],auto:j['grades']}
            probabilities={key:float(head.predict_proba([calc[n,key]])[0,1])
                for key,g in base.items() if g['dl']=='S' and calc[n,key] is not None}
            for mode,t in [('control',2),('majority',.5),('conservative',.75)]:
                grades={key:gated({**g,'dl':'C'}) if probabilities.get(key,0)>=t else g for key,g in base.items()}
                horizon=j['v3'] if grades[auto]['dl']!=base[auto]['dl'] else j['capped']
                scopes=['all',m['split']]+(['hard'] if n in hard else [])
                for scope in scopes:
                    metrics[mode+'/'+scope].update(cases=1,horizon=int(horizon==m['group']),
                        false=int(m['group']==LABELS['other']!=horizon),missed=int(horizon==LABELS['other']!=m['group']))
                for c in (c for c in cells if c['n']==n):
                    key=f"{c['at']}_{c['side']}";dim=c['dim'];ref=c['reference']
                    old=base[key][dim];grade=grades[key][dim];hit=grade==ref
                    for scope in [*scopes,dim]:
                        metrics[mode+'/'+scope].update(cells=1,correct=int(hit),strict=int(hit and key==auto),
                                                     rescued=int(hit and grade!=old),lost=int(not hit and old==ref))
                out.append(dict(n=n,profile=profile,arm=mode,probabilities=probabilities,
                                changed=[key for key in base if base[key]!=grades[key]],horizon=horizon))
    assert (metrics['control/all']['horizon'],metrics['control/all']['correct'],metrics['control/all']['strict'])==(122,412,302)
    save(trial/'DL九十根临界位置回放.json',dict(metrics=metrics,rows=out))
    for arm in ('control','majority','conservative'):print(arm,metrics[arm+'/all'],metrics[arm+'/dl'])


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ('study','source','trial'):p.add_argument(k,type=Path)
    run(**vars(p.parse_args()))
