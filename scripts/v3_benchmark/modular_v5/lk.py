"""Direction-normalized contour facts in an explicitly supplied parent.

Equal temporal thirds describe distribution changes, not shoulder boundaries.
The caller supplies structure and launch; this module does not verify either.
"""
import numpy as np
from .contracts import ModuleResult

FEATURES = ('present', 'head_position', 'head_to_tail', 'terminal_step',
            'last_close_position', 'total_variation',
            'early_center', 'early_floor', 'early_spread',
            'middle_center', 'middle_floor', 'middle_spread',
            'late_center', 'late_floor', 'late_spread',
            'center_rise', 'floor_rise', 'spread_change')


def measure(context):
    spans = {'parent': context.parent}
    if context.parent is None:
        return ModuleResult('lk', context.key, 'lk_temporal_distribution_v1',
                            'missing_evidence', {'vector': [0.] * len(FEATURES)}, spans).validate(context)
    start, end = context.parent
    rows = context.dataset['bars'][start:end+1]
    if len(rows) < 9:
        return ModuleResult('lk', context.key, 'lk_temporal_distribution_v1',
                            'missing_evidence', {'vector': [0.] * len(FEATURES)}, spans).validate(context)
    sign = 1 if context.side == 'long' else -1
    close = sign * np.asarray([b['Close'] for b in rows], dtype=float)
    body = sign * np.asarray([(b['Open']+b['Close'])/2 for b in rows], dtype=float)
    lo, hi = np.quantile(close, [.1, .9])
    width = max(float(hi-lo), float(np.median([b['High']-b['Low'] for b in rows])), 1e-8)
    smooth = np.median(np.lib.stride_tricks.sliding_window_view(body, 3), axis=1)
    head = int(np.argmin(smooth)) + 1
    blocks = np.array_split(np.arange(len(rows)), 3)
    facts = dict(present=1., head_position=head/(len(rows)-1),
                 head_to_tail=float((np.median(body[-8:])-smooth[head-1])/width),
                 terminal_step=float((np.median(body[-3:])-np.median(body[-8:-3]))/width),
                 last_close_position=float((close[-1]-lo)/width),
                 total_variation=float(np.abs(np.diff(body)).sum()/(width*(len(rows)-1))))
    for name, indices in zip(('early', 'middle', 'late'), blocks):
        values=body[indices]; q=np.quantile(values, [.1, .2, .5, .8])
        facts.update({name+'_center':float((q[2]-lo)/width),
                      name+'_floor':float((q[0]-lo)/width),
                      name+'_spread':float((q[3]-q[1])/width)})
        spans[name+'_temporal_block']=[start+int(indices[0]), start+int(indices[-1])]
    facts.update(center_rise=facts['late_center']-facts['early_center'],
                 floor_rise=facts['late_floor']-facts['early_floor'],
                 spread_change=facts['late_spread']-facts['early_spread'])
    facts['vector']=[facts[k] for k in FEATURES]
    spans['smoothed_head']=[start+head]*2
    return ModuleResult('lk', context.key, 'lk_temporal_distribution_v1',
                        'measured', facts, spans).validate(context)
