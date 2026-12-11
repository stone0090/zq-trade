"""Expose the exact twelve inherited TY alternatives without assigning a grade.

No reference bounds, case identity or letter is accepted. Public facts expose
only the eleven prior columns; compatibility14 is an internal adapter. The
inherited launch hypothesis remains explicit and unverified.
"""
import numpy as np
from . import research_runtime  # Establish existing benchmark import paths.
from .contracts import ModuleResult
from .ty import KEEP,NAMES
from v3_entry_events import measure_entry

def frame(bars,side):
    if side not in ('long','short'):raise ValueError('A market direction is required')
    if len(bars)<48:return None
    sign=1 if side=='long' else -1;o,c=(sign*np.array([r[k] for r in bars]) for k in ('Open','Close'));h,l=(sign*np.array([r[k] for r in bars]) for k in (('High','Low') if sign==1 else ('Low','High')));event=len(bars)-int(measure_entry(bars,side)['proposal_bars']);candidates=[]
    for gap in (0,1):
        stop=event-gap
        for length in range(3,9):
            start=stop-length
            if start<32:raise ValueError('Inherited TY requires a closed local scale history')
            typical=max(float(np.median(h[start-32:start]-l[start-32:start])),1e-8);close=c[start:stop];op=o[start:stop];high=h[start:stop];low=l[start:stop];upper=np.maximum(op,close);lower=np.minimum(op,close);overlap=np.maximum(0,np.minimum(high[1:],high[:-1])-np.maximum(low[1:],low[:-1]));overlap=float(np.median(overlap/np.maximum(typical*.05,np.minimum((high-low)[1:],(high-low)[:-1]))));slope=abs(np.polyfit(np.arange(length),close,1)[0])*(length-1)/typical;body_span=(max(upper)-min(lower))/typical;body_max=max(upper-lower)/typical;dispersion=np.ptp(close)/typical;compact=1/(1+slope+body_span+dispersion);strength=compact*(.5+.5*overlap)*np.sqrt(length)/(1+gap/length);level=float(np.quantile(h[max(0,start-90):start],.90));metrics=[length,gap,slope,body_span,body_max,dispersion,overlap,(max(high)-min(low))/typical,(level-close[-1])/typical,(c[event]-o[event])/typical,(c[-1]-o[event])/typical,np.median(upper-lower)/typical,(h[-1]-c[-1])/typical];candidates.append(dict(span=[start,stop-1],strength=float(strength),metrics=metrics))
    index=max(range(len(candidates)),key=lambda i:candidates[i]['strength']);four=max((r for r in candidates if r['metrics'][0]>=4),key=lambda r:r['strength']);ratio=float(four['strength']/candidates[index]['strength'])
    for r in candidates:r['facts14']=[*map(float,r.pop('metrics')),ratio];r['prior_facts']=dict(zip(NAMES,np.asarray(r['facts14'])[list(KEEP)].tolist()))
    return dict(launch=event,candidates=candidates,legacy_index=index)

def observation(frame,index=None):
    if frame is None:return None
    index=frame['legacy_index'] if index is None else index;r=frame['candidates'][index]
    return dict(span=r['span'],launch=frame['launch'],facts=r['facts14'])

def produce(context):
    if context.parent is not None or context.launch is not None:raise ValueError('Reference parent/launch bounds forbidden')
    f=frame(context.dataset['bars'],context.side)
    if f is None:return ModuleResult('ty',context.key,'ty_inherited_twelve_candidates_v1','missing_evidence',dict(reason='insufficient_local_scale_history'),{}).validate(context)
    candidates=[dict(span=r['span'],strength=r['strength'],prior_facts=r['prior_facts'],standard_minimum_count=r['span'][1]-r['span'][0]+1>=4) for r in f['candidates']];facts=dict(launch_hypothesis=f['launch'],legacy_selected_index=f['legacy_index'],candidates=candidates,scope='Candidate geometry only, not certified TY or launch. Three-bar alternatives retained for compatibility audit; standard minimum four is exposed separately. No missing/negative reference is manufactured.')
    return ModuleResult('ty',context.key,'ty_inherited_twelve_candidates_v1','measured',facts,dict(search=[min(r['span'][0] for r in candidates),max(r['span'][1] for r in candidates)])).validate(context)
