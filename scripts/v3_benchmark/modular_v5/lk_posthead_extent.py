"""Separate a closed post-head range from a fixed tail and any true shoulder.

The one research factor uses all closes after the SAME measured global head
for the four late-distribution slots. It does not certify shoulder boundaries,
change the market parent/cutoff, or infer any grade or startup qualification.
"""
from contextlib import contextmanager
from unittest.mock import patch
import numpy as np
from .contracts import ModuleResult
from . import lk_partial
from .lk_observation import measure as observe_structure

MODES=('legacy32','posthead')
LATE=('late_median','late_floor','late_spread','late_directness')


def geometry(span,head,bars,side):
    if side not in ('long','short'):raise ValueError('A market direction is required')
    start,end=span
    if not 0<=start<=head<end<len(bars):raise ValueError('A closed head and subsequent observations are required')
    rows=bars[start:end+1];sign=1 if side=='long' else -1
    close=sign*np.asarray([r['Close'] for r in rows],dtype=float)
    low,high=np.quantile(close,[.1,.9]);unit=float(np.median([r['High']-r['Low'] for r in rows]));width=max(float(high-low),unit,1e-8)
    result={}
    for mode,first in [('legacy32',max(head+1,end-31)),('posthead',head+1)]:
        values=close[first-start:];q=np.quantile(values,[.1,.2,.5,.8])
        result[mode]=dict(span=[first,end],bars=len(values),late_facts=dict(late_median=float((q[2]-low)/width),late_floor=float((q[0]-low)/width),late_spread=float((q[3]-q[1])/width),late_directness=float(abs(values[-1]-values[0])/max(float(np.abs(np.diff(values)).sum()),unit,1e-8))))
    return dict(parent=list(span),head=int(head),normalizer=dict(low=float(low),width=float(width),median_range=unit),ranges=result,whole_shoulder='not_inferred',scope='Temporal geometry only; the global head is an inherited hypothesis, not a certified shoulder start. No PT qualification or startup is inferred.')


def alter(observation,bars,side,mode):
    if mode not in MODES:raise ValueError('Choose a frozen range factor')
    if mode=='legacy32' or observation is None:return observation
    r=geometry(observation['span'],observation['head'],bars,side)['ranges']['posthead']
    return {**observation,'facts':{**observation['facts'],**r['late_facts']},'late_context':r['span'],'late_context_role':'whole_posthead_not_certified_shoulder'}


def produce(context):
    r=observe_structure(context)
    if r.status!='measured':return ModuleResult('lk',context.key,'lk_posthead_extent_v1','missing_evidence',dict(reason=r.facts.get('reason','missing_parent')),dict(parent=context.parent)).validate(context)
    facts=geometry(context.parent,r.facts['global_head']['bar'],context.dataset['bars'],context.side)
    facts['local_pullback']=r.facts['legacy_local_pullback']
    facts['cutoff_role']='inherited_launch_hypothesis' if context.launch is not None else 'closed_market_parent'
    return ModuleResult('lk',context.key,'lk_posthead_extent_v1','measured',facts,dict(parent=context.parent,global_head=[facts['head'],facts['head']],legacy32=facts['ranges']['legacy32']['span'],posthead=facts['ranges']['posthead']['span'])).validate(context)


@contextmanager
def candidate_scope(mode):
    if mode not in MODES:raise ValueError('Choose a frozen range factor')
    original=lk_partial.enrich
    def measured(observation,bars,side):return alter(original(observation,bars,side),bars,side,mode)
    with patch.object(lk_partial,'enrich',measured):yield
