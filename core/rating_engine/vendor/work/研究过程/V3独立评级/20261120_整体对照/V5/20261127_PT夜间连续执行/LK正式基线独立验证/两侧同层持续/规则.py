"""Compare sustained price levels when the late pullback stays inside the same right shoulder."""
from core.rating_engine.paths import REPO_ROOT
from math import ceil, sqrt
from pathlib import Path
import runpy
import sys

import numpy as np

PARTITION=Path(__file__).resolve().parents[3]/'模块化研究/LK尾部实体集中段独立定位/实体中点分段.py'
sys.path.insert(0,str(REPO_ROOT))
segment=runpy.run_path(str(PARTITION))['segments']
DEPENDENCIES=[PARTITION]
INCUMBENT='B'


def nominate(market, p, caption):
    trace=caption['stages'][-1]['trace']
    obs=caption['observed']
    if trace['sha']!=p['entry_sha'] or trace['arms']['facts']!='A' or trace['arms']['shape'] is not None:
        return dict(status='no_independent_numeric_A')
    if not obs or obs['local_status']!='measured':
        return dict(status='no_measured_local_pullback')
    start,end=obs['span']
    peak,pullback=(obs[k] for k in ('peak','low'))
    if not start<peak<pullback<end<=p['bar']:
        return dict(status='invalid_reaction_sequence')
    bars=market['bars'][:p['bar']+1]
    waves=segment(bars,(start,end))['segments']
    if not waves:
        return dict(status='no_traded_layers')
    a,b=waves[-1]
    if not a<=pullback<end or b!=end:
        return dict(status='different_terminal_layer')
    required=ceil(sqrt(end-start+1))
    if b-a+1<required:
        return dict(status='terminal_layer_too_short')

    def covered(x,y):
        values=[(r['Open']+r['Close'])/2. for r in bars[x:y+1]]
        return list(map(float,np.quantile(values,[.25,.5,.75])))

    recent=covered(a,b)
    earlier=[]
    for x,y in waves[:-1]:
        if y>=peak or y-x+1<required:
            continue
        old=covered(x,y)
        if recent[0]<=old[1]<=recent[2] and old[0]<=recent[1]<=old[2]:
            earlier.append(dict(span=[x,y],central=old,period=y-x+1))
    if not earlier:
        return dict(status='no_shared_earlier_layer')
    settled=all(b-a+1>=block['period'] for block in earlier)
    return dict(status='measured',prior=earlier,terminal=[a,b],terminal_core=recent,pullback=pullback,
                proposal='A' if settled else None)
