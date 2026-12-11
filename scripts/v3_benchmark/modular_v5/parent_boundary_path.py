"""Boundary-relative close trajectory using the existing parent price scale.

Retain the original descriptor's preceding16-bar region and candidate window.
Sampling makes their paths observable; it neither certifies independence nor
changes the proposed boundary. No target clock, parent truth or grade input.
"""
import numpy as np
from .contracts import ModuleResult

PRE=tuple(f'preceding_close_{i:02}' for i in range(16))
BODY=tuple(f'candidate_close_{i:02}' for i in range(32))
FEATURES=(*PRE,*BODY)
VERSION='parent_boundary_close16_32_v1'


def measure(context,span):
    if context.parent is not None or context.launch is not None or len(context.dataset['bars'])!=context.at+1:raise ValueError('Blank closed market context required')
    start,end=span
    if not 6<=start<end<=context.at or end-start<8:raise ValueError('Existing eligible candidate span required')
    rows=context.dataset['bars'];sign=1 if context.side=='long' else -1
    close=sign*np.asarray([b['Close'] for b in rows[:end+1]],dtype=float);a=max(0,start-16);before=close[a:start];inside=close[start:end+1]
    floor,roof=np.quantile(inside,[.08,.92]);unit=max(float(np.median([b['High']-b['Low'] for b in rows[max(0,end-60):end+1]])),1e-8);width=max(float(roof-floor),unit)
    def sample(v,size):return list(map(float,np.interp(np.linspace(0.,1.,size),np.linspace(0.,1.,len(v)),(v-floor)/width)))
    values=[*sample(before,16),*sample(inside,32)]
    return ModuleResult('dl',context.key,VERSION,'measured',dict(named_path=dict(zip(FEATURES,values)),vector=values,preceding_actual_bars=len(before),candidate_actual_bars=len(inside),floor=float(floor),roof=float(roof),unit=unit,width=width,scope='Existing16-bar prelude and whole candidate close path only; no new candidate, head, shoulder or independence inference.'),dict(preceding=[a,start-1],candidate=[start,end])).validate(context)
