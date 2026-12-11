"""Retain non-dominant confirmed swing groups as PT hypotheses.

The frozen producer kept one maximum-visit group per width/step, before its
trained selector could compare price objects. Preserve every original option
and append other groups satisfying that same confirmation and clustering rule.
No band, reference price, label or case identity enters this producer.
"""
import numpy as np
from . import research_runtime  # Set up legacy benchmark import path.
from v5_onset_rank import arrays
from v5_parent_excursions import swings
from v5_excursion_band_rank import options as ORIGINAL_OPTIONS
from v5_band_diagnostic import reaction_facts
from v5_band_close_transition import observed_layers
from evaluate_v3_frozen import analyze,fingerprint
from v5_band_diagnostic import auto_band


def confirmed_groups(rows,wick=True):
    _,high,low,close=arrays(rows,'long')
    unit=max(float(np.median((high-low)[-64:])),1e-8);result=[]
    for width in (96,180):
        count=min(width,len(close));offset=len(rows)-count
        h,l,c=high[-count:],low[-count:],close[-count:]
        for multiple in (1.5,3.):
            turns=swings(c,unit*multiple);peaks=[];last_low=0
            for pivot,kind,confirmed in turns:
                if kind=='low':last_low=pivot
                elif wick:
                    peak=last_low+int(np.argmax(h[last_low:confirmed+1]))
                    if peak<confirmed and (not peaks or peak>peaks[-1]):peaks.append(peak)
                else:peaks.append(pivot)
            seen=set()
            for anchor in peaks:
                indices=tuple(i for i in peaks if abs(h[i]-h[anchor])<=unit/2)
                if len(indices)<2 or indices in seen:continue
                seen.add(indices)
                depths=[(min(h[a],h[b])-min(l[a:b+1]))/unit for a,b in zip(indices,indices[1:])]
                result.append(dict(width=width,step=multiple,bars=[int(i+offset) for i in indices],
                    level=float(np.median(h[list(indices)])),min_retreat=float(min(depths))))
    return result


def extend_options(bars,window,prior,bounds=None,wick=False):
    options,unit=ORIGINAL_OPTIONS(bars,window,prior,bounds,wick)
    start,end=bounds if bounds is not None else (0,len(bars)-2)
    half=(prior[1]-prior[0])/2;mid=float(np.mean(prior));last=bars[-1]['Close']
    levels={v['center'] for v in options}
    for group in confirmed_groups(bars[start:end+1],wick):
        level=group['level']
        if level in levels:continue
        levels.add(level);band=[level-half,level+half]
        physical=list(map(float,reaction_facts(window,band)))
        conditions,_=observed_layers(window,band);visits=[start+i for i in group['bars']]
        x=[(level-mid)/unit,(level-last)/unit,len(visits),
            np.log1p(visits[-1]-visits[0]),np.log1p(len(bars)-1-visits[-1]),
            group['step'],group['width']/180,np.log1p(group['min_retreat']),*physical]
        options.append(dict(center=level,coords=visits,x=x,grade_features=physical+conditions))
    return options,unit


def prepare_expanded(dataset,key,parent=None,wick=False):
    """Explicit counterpart of frozen prepare(), without patching shared globals."""
    at,side=key.split('_')
    if side!='long':return []
    at=int(at);bars=dataset['bars'][:at+1]
    if parent is None:
        prefix={**dataset,'bars':bars,'cutoff':bars[-1]['time']}
        main=analyze(dict(dataset=prefix,sha256=fingerprint(prefix)),side)['structure']['main']
    else:main=parent
    if not main:return []
    start,end=main;end=min(end,at-1)
    if end-start<5:return []
    window=bars[start:end+1]
    return extend_options(bars,window,auto_band(window),(start,end),wick)
