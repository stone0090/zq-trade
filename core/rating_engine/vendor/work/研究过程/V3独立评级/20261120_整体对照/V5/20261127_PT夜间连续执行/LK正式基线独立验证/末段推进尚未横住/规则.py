"""Use independently confirmed forward drift when the main contour already votes B."""
from core.rating_engine.paths import REPO_ROOT
from pathlib import Path
import runpy
import sys

ROOT=Path(__file__).resolve().parents[3]
MODEL=ROOT/'模块化研究/LK低位停留与回高横住的两段定位/比对两端停留.py'
DEPENDENCIES=[MODEL]
sys.path.insert(0,str(REPO_ROOT))
fit=runpy.run_path(str(MODEL))['model']
INCUMBENT='A'


def nominate(market, prediction, caption):
    trace=caption['stages'][-1]['trace']
    observation=caption['observed']
    if trace['sha']!=prediction['entry_sha'] or trace['arms']['shape']!='B' or trace['arms']['facts']=='A':
        return dict(status='no_overall_B_support')
    if not observation or observation['local_status']!='measured':
        return dict(status='missing_native_pullback')
    end=observation['span'][1]
    begin=observation['low']+1
    near=observation['late_context']
    if begin+3>end or near[1]!=end or end>prediction['bar']:
        return dict(status='no_complete_prelaunch_tail')
    bars=market['bars'][:prediction['bar']+1]
    if prediction['direction']=='short':
        bars=[{'Open':-r['Open'],'Close':-r['Close']} for r in bars]
    natural=[begin,end]
    focal=fit(bars,natural,'long')
    late=fit(bars,near,'long')
    values=[focal,late]
    p='B' if all(v is not None and v['stage']=='pushing' and v['right'] is None for v in values) else None
    return dict(status='measured',after_pullback=natural,native_tail=near,
                tail_fit=focal,near_fit=late,proposal=p)
