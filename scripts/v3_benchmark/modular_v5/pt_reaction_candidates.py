"""Grade-free price proposals from the frozen upper-reaction witness geometry.

These are price hypotheses, not certified independent reactions or PT A grades.
All old expanded options remain intact. Only the PT caller opts into this pool;
the shared parent and the other heads keep their accepted producers.
"""
import numpy as np
from scipy.signal import find_peaks
from .contracts import Context,ModuleResult,digest
from .pt_pool import prepare_expanded as original_prepare
from .parent_pt_reactions import winner
from core import teacher_v3_runtime as runtime
from v3_entry_events import measure_entry
from v5_band_diagnostic import auto_band,reaction_facts
from v5_band_close_transition import observed_layers


def proposals(context,parent,launch):
    if context.side!='long':return []
    if not 1<=launch<=context.at:raise ValueError('Closed launch hypothesis required')
    if parent is None:return []
    start,end=parent
    if not 0<=start<=end<=context.at:raise ValueError('Parent outside assessment prefix')
    end=min(end,launch-1)
    if end-start<6:return []
    bars=context.dataset['bars'];rows=bars[start:end+1]
    h,l,c=np.array([[b[k] for b in rows] for k in ('High','Low','Close')])
    unit=max(float(np.median(h-l)),1e-8);peaks=find_peaks(h,prominence=unit)[0]
    upper=float(np.quantile(c,.75));reached=max(b['High'] for b in bars[launch:]);choices=[]
    for top in h[peaks]:
        lower,higher=float(top-unit/2),float(top+unit/2)
        if top<upper or lower>reached:continue
        previous=np.flatnonzero(c>higher);last=int(previous[-1]) if len(previous) else -1
        sequence=[]
        for i in [int(i) for i in peaks if i>last and lower<=h[i]<=higher]:
            if not sequence:sequence.append(i);continue
            j=sequence[-1]
            if np.any(h[j+1:i]<lower) and min(l[j:i+1])<=lower-2*unit:sequence.append(i)
            elif h[i]>h[j]:sequence[-1]=i
        if len(sequence)<3:continue
        j=sequence[-1]
        if not np.any(h[j+1:]<lower) or min(l[j:])>lower-2*unit:continue
        depths=[float((min(h[a],h[b])-min(l[a:b+1]))/unit) for a,b in zip(sequence,sequence[1:])]
        choices.append(dict(center=float(top),band=[lower,higher],pivots=[i+start for i in sequence],
            reaction_unit=unit,parent=[start,end],launch=launch,min_retreat=min(depths),
            rule='frozen_prominence1_width1_retreat2_upper75_geometry'))
    return choices


def expanded_pair(context,parent,launch):
    pair=original_prepare(context.dataset,f'{context.at}_{context.side}',parent=parent,wick=True)
    if not pair:return pair,[]
    original,unit=pair;options=list(original);rows=context.dataset['bars'];end=min(parent[1],context.at-1)
    start=parent[0];window=rows[start:end+1];prior=auto_band(window);half=(prior[1]-prior[0])/2;mid=float(np.mean(prior));last=rows[-1]['Close']
    existing={v['center'] for v in options};added=[]
    for proposal in proposals(context,parent,launch):
        center=proposal['center']
        if center in existing:continue
        existing.add(center);band=[center-half,center+half];coords=proposal['pivots']
        physical=list(map(float,reaction_facts(window,band)));conditions,_=observed_layers(window,band)
        # Preserve the existing feature meanings: prominence in units, window/180,
        # visit span/age, and retreat. New search geometry is explicit in receipts.
        x=[(center-mid)/unit,(center-last)/unit,len(coords),np.log1p(coords[-1]-coords[0]),
            np.log1p(context.at-coords[-1]),1.,(proposal['parent'][1]-start+1)/180,
            np.log1p(proposal['min_retreat']),*physical]
        options.append(dict(center=center,coords=coords,x=x,grade_features=physical+conditions))
        added.append(proposal)
    return (options,unit),added


def prepare(dataset,key,parent=None,wick=False):
    at,side=key.split('_');context=Context.freeze(dataset,int(at),side)
    if side!='long' or not wick:return original_prepare(dataset,key,parent=parent,wick=wick)
    if parent is None:parent=runtime.select_structure(dict(dataset=context.dataset,sha256=digest(context.dataset)),side)['main']
    launch=len(context.dataset['bars'])-int(measure_entry(context.dataset['bars'],side)['proposal_bars'])
    return expanded_pair(context,parent,launch)[0]


def produce(context,selector):
    if context.parent is not None or context.launch is not None:raise ValueError('Expected bounds cannot enter market PT proposals')
    parent=runtime.select_structure(dict(dataset=context.dataset,sha256=digest(context.dataset)),context.side)['main']
    if context.side!='long' or parent is None:
        return ModuleResult('pt',context.key,'pt_reaction_candidates_v1','missing_evidence',dict(reason='long_parent_required'),{}).validate(context)
    launch=len(context.dataset['bars'])-int(measure_entry(context.dataset['bars'],context.side)['proposal_bars'])
    pair,added=expanded_pair(context,parent,launch)
    if not pair:return ModuleResult('pt',context.key,'pt_reaction_candidates_v1','missing_evidence',dict(reason='empty_pool'),{}).validate(context)
    options,unit=pair;center,_=winner(pair,selector);index=int(np.argsort(selector.predict([o['x'] for o in options]))[0])
    end=min(parent[1],context.at-1);prior=auto_band(context.dataset['bars'][parent[0]:end+1]);half=(prior[1]-prior[0])/2
    return ModuleResult('pt',context.key,'pt_reaction_candidates_v1','measured',dict(selected_center=float(center),selected_band=[float(center-half),float(center+half)],
        selected_coords=options[index]['coords'],unit=float(unit),old_options=len(options)-len(added),added=added,launch_hypothesis=launch,
        scope='Market price hypotheses only; frozen old selector, fixed common parent, no PT letter input or forced grade.'),dict(parent=parent,price_window=[parent[0],end],reaction_window=[parent[0],min(parent[1],launch-1)])).validate(context)
