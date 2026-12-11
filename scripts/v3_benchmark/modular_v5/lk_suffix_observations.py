"""Unselected post-minimum suffix hypotheses, with explicit pivot roles.

Reuse the frozen median3 turn detector without a new threshold. Its minimum,
peaks, lows and resulting suffixes are observations, not certified shoulders.
The caller owns the parent and cutoff; this producer guesses no launch.
"""
import numpy as np
from .contracts import ModuleResult
from .lk_observation import measure as observe

VERSION='lk_postminimum_turn_suffix_hypotheses_v1'


def measure(context):
    original=observe(context);spans={'parent':context.parent}
    if original.status!='measured':
        return ModuleResult('lk',context.key,VERSION,'missing_evidence',
            dict(reason=original.facts['reason'],candidates=[]),spans).validate(context)
    start,end=context.parent;sign=1 if context.side=='long' else -1
    rows=context.dataset['bars'][start:end+1]
    close=sign*np.asarray([r['Close'] for r in rows]);body=sign*np.asarray([(r['Open']+r['Close'])/2 for r in rows])
    floor,roof=np.quantile(close,[.1,.9]);unit=float(np.median([r['High']-r['Low'] for r in rows]));width=max(float(roof-floor),unit,1e-8)
    minimum=original.facts['global_head']['bar'];roles={minimum:['global_median3_minimum']}
    for kind,key in [('confirmed_median3_peak','peaks'),('confirmed_median3_low','lows')]:
        for at in original.facts['turns'][key]:
            if at>=minimum:roles.setdefault(at,[]).append(kind)
    candidates=[]
    for at in sorted(roles):
        q=np.quantile(body[at-start:],[.1,.2,.5,.8]);candidates.append(dict(span=[at,end],start_roles=roles[at],
            pivot_support=[at-1,at+1],facts=dict(bars=end-at+1,duration_fraction=(end-at+1)/len(rows),
                body_center=float((q[2]-floor)/width),body_floor=float((q[0]-floor)/width),body_spread=float((q[3]-q[1])/width))))
    return ModuleResult('lk',context.key,VERSION,'measured',dict(candidates=candidates,
        minimum_bar=minimum,turns=original.facts['turns'],legacy_local_pullback=original.facts['legacy_local_pullback'],
        selected_shoulder=None,cutoff_role=original.facts['cutoff_role'],
        limitations='No selected shoulder, grade, or inferred whole left/head/right chain'),spans).validate(context)
