"""Supervise candidate window bounds, keeping reference coordinates out of market inference."""
import argparse
import re
from collections import Counter
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from evaluate_v3_frozen import read, save, fingerprint
from v3_entry_events import measure_entry
from v5_onset_rank import arrays


def window_rows(bars,side):
    at=len(bars)-1
    data=arrays(bars,side)
    op,h,l,c=data
    unit=max(float(np.median(h[at-50:at-10]-l[at-50:at-10])),1e-7)
    launch=len(bars)-int(measure_entry(bars,side)['proposal_bars'])
    options=[]
    unit_before={s:max(float(np.median(h[s-35:s]-l[s-35:s])),1e-7) for s in range(at-22,at)}
    for end in range(at-14,at):
        for n in range(2,9):
            start=end+1-n
            o=op[start:end+1];z=c[start:end+1]
            upper=np.maximum(o,z);lower=np.minimum(o,z)
            high,low=max(upper),min(lower)
            width=(high-low)/unit
            drift=abs(np.mean(z[-2:])-np.mean(z[:2]))/unit
            jump=max(abs(np.diff(z)))/unit
            start_unit=unit_before[start]
            scale=unit/start_unit
            old=np.log1p(n)/(1+(width+drift+jump)*scale)/(1+.09*(launch-end-1)) if end<launch else 0.
            previous=start-1;after=end+1
            def outside(index):
                return max(0.,low-c[index],c[index]-high)/unit
            internal=np.maximum(0,np.minimum(upper[1:],upper[:-1])-np.maximum(lower[1:],lower[:-1]))
            mid=(low+high)*.5
            feats=[n,at-end,launch-end,width,drift,jump,
                   np.ptp(z)/unit, np.mean(abs(z-o))/unit, np.max(abs(z-o))/unit,
                   np.median(h[start:end+1]-l[start:end+1])/unit,
                   np.mean(internal)/unit,
                   outside(previous),outside(after),
                   abs(c[previous]-op[previous])/unit,abs(c[after]-op[after])/unit,
                   (c[after]-mid)/unit,(c[previous]-mid)/unit,
                   (max(z)-min(z))/max(np.median(h[start:end+1]-l[start:end+1]),.01*unit),
                   (c[at]-mid)/unit,abs(c[at]-op[at])/unit,
                   ((c[end]-c[start])/unit)/max(n-1,1)]
            options.append((start,end,old,feats))
    return options


def model(training):
    xx=[];yy=[];ww=[]; seen=set()
    for chart in training:
        if chart['identity'] in seen:continue
        seen.add(chart['identity'])
        ref=chart['reference'];choices=chart['options']
        hits=[(a,b)==ref for a,b,_,_ in choices]
        if not any(hits):continue
        for (_,_,_,x),hit in zip(choices,hits):
            xx.append(x);yy.append(hit);ww.append(.5 if hit else .5/(len(hits)-1))
    reg=make_pipeline(StandardScaler(),LogisticRegression(C=.5,max_iter=750,random_state=711))
    return reg.fit(xx,yy,logisticregression__sample_weight=ww)


def load_charts(study,source,trial):
    folder=trial/'整理中断与承接'
    spans={n:(a,b) for n,a,b in (map(int,row.split()) for row in (folder/'有出处的小区间.tsv').read_text().splitlines())}
    meta={r['n']:r for r in read(study/'manifest.json')}
    cs={c['n']:c for c in read(study/'full-visits-cells.json') if c['dim']=='ty'}
    ds=read(source/'读图行情.json');charts=[]
    for n,(a,b) in spans.items():
        m=meta[n];cell=cs[n];note=read(source/f'{n:03}_逐维精读.json')
        text=note['ty_note']
        assert fingerprint(note)==m['annotation_sha'] and a<=b<cell['at']
        assert all(re.search(r'(?<!\d)'+str(i)+r'(?!\d)',text) for i in (a,b))
        market=ds[str(n)];bars=market['bars'][:cell['at']+1]
        assert fingerprint({**market,'bars':bars,'cutoff':bars[-1]['time']})==cell['input_sha']
        j=read(trial/f'前置修正组合回放/predictions/{n:03}.json')
        charts.append(dict(n=n,reference=(a,b),profile=j['profile'],cluster=m['cluster'],split=m['split'],
                           identity=(m['symbol'],bars[a]['time'],bars[b]['time'],cell['side']),sha=cell['input_sha'],
                           options=window_rows(bars,cell['side'])))
    return charts


def run(study,source,trial):
    charts=load_charts(study,source,trial);rows=[];stats={}
    for profile in sorted({r['profile'] for r in charts}):
        train=set(read(study/f'profiles-visits/{profile}.json')['train_clusters'])
        clf=model([r for r in charts if r['split']=='development' and r['cluster'] in train])
        for r in charts:
            if r['profile']!=profile:continue
            assert r['cluster'] not in train
            opts=r['options'];ref=np.array(r['reference'])
            a=max(opts,key=lambda v:v[2])[:2]
            b=opts[int(clf.decision_function([o[3] for o in opts]).argmax())][:2]
            for name,span in [('geometric',a),('supervised',b)]:
                delta=np.abs(np.array(span)-ref)
                entry=stats.setdefault(name+'/'+r['split'],Counter())
                entry.update(cases=1,exact=int(delta.max()==0),within_one=int(delta.max()<=1),
                             correct_length_side=int((span[1]-span[0]>=3)==(ref[1]-ref[0]>=3)))
            rows.append(dict(n=r['n'],sha=r['sha'],profile=profile,ref=ref.tolist(),geometric=a,supervised=b))
    save(trial/'整理中断与承接/候选排序坐标回放.json',dict(stats=stats,rows=rows))
    print(stats)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for key in ('study','source','trial'):p.add_argument(key,type=Path)
    run(**vars(p.parse_args()))
