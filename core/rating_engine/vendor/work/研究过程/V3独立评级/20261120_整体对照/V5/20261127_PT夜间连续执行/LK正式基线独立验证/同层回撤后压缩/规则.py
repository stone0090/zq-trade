"""Recognize contraction after a pullback wholly within a single sustained contour layer."""
from core.rating_engine.paths import REPO_ROOT
from math import ceil, sqrt
from pathlib import Path
from statistics import median
import runpy
import sys

HERE=Path(__file__).resolve().parent
MODEL=HERE.parents[2]/'模块化研究/LK尾部实体集中段独立定位/实体中点分段.py'
sys.path.insert(0,str(REPO_ROOT))
segments=runpy.run_path(str(MODEL))['segments']
DEPENDENCIES=[MODEL]
INCUMBENT='A'


def nominate(market, pred, caption):
    trace=caption['stages'][-1]['trace']
    if trace['sha']!=pred['entry_sha'] or trace['arms']['facts']!='A' or trace['arms']['shape']=='B':
        return dict(status='no_independent_A_support')
    obs=caption['observed']
    if not obs or obs['local_status']!='measured':
        return dict(status='no_local_pullback')
    start,stop=obs['span']
    peak,low=obs['peak'],obs['low']
    data=market['bars'][:pred['bar']+1]
    assert stop<=pred['bar']
    seq=segments(data,obs['span'])['segments']
    if not seq:
        return dict(status='no_terminal_layer')
    a,b=seq[-1]
    if not a<=peak<low<b==stop:
        return dict(status='last_pullback_crossed_layers')
    prior=data[a:low+1]
    later=data[low+1:b+1]
    min_duration=ceil(sqrt(b-start+1))
    if min(len(prior),len(later))<min_duration:
        return dict(status='insufficient_persistence')
    sign=1 if pred['direction']=='long' else -1
    early_width=median(x['High']-x['Low'] for x in prior)
    late_width=median(x['High']-x['Low'] for x in later)
    body=lambda candles:median(abs(x['Close']-x['Open']) for x in candles)
    center=lambda candles:median(sign*(x['Open']+x['Close'])/2. for x in candles)
    earlier_center,later_center=center(prior),center(later)
    edge=max(sign*x['High' if sign==1 else 'Low'] for x in prior)
    earlier_body,later_body=body(prior),body(later)
    still_held=max(sign*x['Close'] for x in later)<=edge
    progress=earlier_center<later_center<=edge and edge-later_center<=early_width
    compress=late_width<early_width and later_body<earlier_body
    return dict(status='measured',prior=[a,low],later=[low+1,b],larger_candle=early_width,
                later_candle=late_width,larger_body=earlier_body,later_body=later_body,
                old_level=sign*earlier_center,new_level=sign*later_center,edge=sign*edge,
                moved_toward_edge=progress,kept_previous_edge=still_held,proposal='S' if (
                    progress and compress and still_held) else None)
