"""Small causal parent-boundary proposal pool from repeated price reactions."""
import argparse
from collections import Counter
from pathlib import Path
import sys
import numpy as np
from .audit import read,save
from .contracts import digest
from .pt import normalize

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from core import teacher_v3_runtime as runtime
from v5_band_diagnostic import auto_band
from v5_band_close_transition import observed_layers
from v5_legacy_parent_choice import hit


def propose(bars,at,side,main):
    if side not in ('long','short'):raise ValueError('Explicit direction required')
    if not main:return []
    left,end=main
    if not 0<=left<=end<=at<len(bars):raise ValueError('Parent must be inside closed prefix')
    base=dict(span=[left,end],origin='base');pool=[base]
    if end-left<17:return pool
    begin=max(0,left-90);rows=normalize(bars[begin:end+1],side)
    original=normalize(bars[left:end+1],side)
    unit=max(float(np.median([r['High']-r['Low'] for r in rows])),1e-8)
    level=float(np.quantile([r['High'] for r in rows],.9))
    bands=[auto_band(original),auto_band(rows),(level-unit*.25,level+unit*.25)]
    for i,band in enumerate(bands):
        _,tr=observed_layers(rows,band);groups=tr['after_return']
        if len(groups)<2:continue
        first=begin+int(groups[0][0]);lo=max(begin,first-32)
        normalized=normalize(bars[lo:first+1],side)
        trough=lo+int(np.argmin([r['Low'] for r in normalized]))
        for start,origin in [(first,'first_return'),(trough,'prior_trough')]:
            if abs(start-left)>90 or end-start<17 or any(v['span']==[start,end] for v in pool):continue
            pool.append(dict(span=[start,end],origin=origin,band_source=i,band=list(map(float,band)),
                             completed_groups=len(groups),first_return=first))
    assert len(pool)<=7
    return pool


def run(study,source,out):
    dest=out/'父窗重复反应候选';read(dest/'spec.json')
    data=read(source/'读图行情.json');refs=read(study/'V5/连续性核验/开发父窗监督.json')
    old={r['n']:r for r in read(study/'V5/连续性核验/变点父窗对照/开发参考窗对照.json')}
    generated=[]
    for ref in refs:
        n=ref['n'];ds=data[str(n)];at=ref['at'];side=ref['side'];bars=ds['bars'][:at+1]
        prefix={**ds,'bars':bars,'cutoff':bars[-1]['time']};assert digest(prefix)==ref['sha']
        main=runtime.select_structure(dict(dataset=prefix,sha256=ref['sha']),side)['main']
        assert main==old[n]['windows']['base']
        pool=propose(bars,at,side,main);assert pool==propose(ds['bars'],at,side,main)
        generated.append(dict(n=n,input_sha=ref['sha'],at=at,side=side,main=main,pool=pool))
    save(dest/'market_candidates.json',generated)
    lookup={r['n']:r for r in refs};stats=Counter();rows=[]
    for r in generated:
        ref=lookup[r['n']];base=bool(r['main'] and hit(r['main'],ref));matched=[v for v in r['pool'] if hit(v['span'],ref)]
        stats.update(cases=1,base=int(base),pool=int(bool(matched)),candidates=len(r['pool']),
                     gain=int(bool(matched) and not base),loss=int(base and not matched))
        rows.append(dict(**r,reference=[ref['start'],ref['end']],base_hit=base,matched=matched))
    save(dest/'score.json',dict(stats=stats,rows=rows,max_candidates=max(len(r['pool']) for r in generated),
        caveat='Development coordinate coverage only. No selection, independent-structure proof, grade or automatic-result improvement.'))
    print(dict(stats),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('study','source','out'):p.add_argument(arg,type=Path)
    run(**vars(p.parse_args()))
