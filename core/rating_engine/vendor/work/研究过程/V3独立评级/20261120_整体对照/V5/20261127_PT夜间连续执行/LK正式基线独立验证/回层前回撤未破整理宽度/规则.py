"""Recheck a C veto when the measured pullback stayed inside the contour width."""
from core.rating_engine.paths import REPO_ROOT
from pathlib import Path
import runpy
import sys

HERE=Path(__file__).resolve().parent
BASE=HERE.parent/'回到原价层并保持/行情证据.py'
MODEL=HERE.parents[2]/'模块化研究/LK尾部实体集中段独立定位/实体中点分段.py'
sys.path.insert(0,str(REPO_ROOT))
measure=runpy.run_path(str(BASE))['measure']
segment=runpy.run_path(str(MODEL))['segments']
DEPENDENCIES=[BASE,MODEL]
INCUMBENT='C'


def nominate(market, p, caption):
    obs=caption['observed']
    trace=caption['stages'][-1]['trace']
    if trace['sha']!=p['entry_sha'] or trace['picks'][-1]['raw']!='C':
        return dict(status='veto_not_from_core_contour')
    if not obs or obs['local_status']!='measured':
        return dict(status='no_completed_local_pullback')
    if any(g=='B' for g in trace['arms'].values()):
        return dict(status='independent_B_contour_evidence')
    # giveback is the peak-to-trough close depth divided by the full
    # machine parent's robust trading width.
    depth=obs['facts']['giveback']
    if not 0<depth<=1.:
        return dict(status='pullback_exceeded_contour_width',relative_depth=depth)
    outcome=measure(market['bars'][:p['bar']+1],p['direction'],obs,segment)
    return {**outcome,'relative_depth':depth,'proposal':'A' if outcome.get('stable_return') else None}
