"""Temporal order of existing post-head troughs; no shoulder boundaries inferred.

The original15 observation is retained exactly. This one added scalar uses its
same directed median3 head, price normalization, turn prominence and distance.
"""
from copy import deepcopy
import numpy as np
from scipy.signal import find_peaks
from .contracts import Context, ModuleResult
from .lk_partial import FEATURES as ORIGINAL, partial

FEATURE = 'posthead_confirmed_trough_order'
FEATURES = (*ORIGINAL, FEATURE)
VERSION = 'lk_existing_posthead_trough_order_v1'


def measure(context, observation):
    if context.parent is not None or context.launch is not None:
        raise ValueError('Expected parent/launch cannot enter order measurement')
    if len(context.dataset['bars']) != context.at+1:
        raise ValueError('Exactly closed market prefix required')
    if observation is None:
        return ModuleResult('lk', context.key, VERSION, 'missing_evidence',
                            dict(value=None, reason='missing_original_observation',
                                 observation=None), {}).validate(context)
    allowed = {'span', 'head', 'peak', 'low', 'facts', 'posthead_context', 'late_context',
               'observed_fields', 'unobserved_fields', 'local_status',
               'local_missing_reason', 'shoulder_coordinates'}
    if set(observation)-allowed or tuple(observation['facts']) != ORIGINAL:
        raise ValueError('Exact unlabelled original15 observation schema required')
    start, end = observation['span']
    if not 0 <= start <= end <= context.at or end-start+1 < 9:
        raise ValueError('Closed original LK measurement window required')
    # Cache ownership is numerical as well as chronological. This is a small
    # fact-parity check, not a selector, classifier or automatic-path replay.
    original = partial(Context.freeze(context.dataset, context.at, context.side, (start, end)))
    for key in ('span', 'head', 'peak', 'low', 'local_status', 'local_missing_reason'):
        if original.get(key) != observation.get(key):
            raise ValueError('Foreign original LK observation coordinates')
    np.testing.assert_allclose(list(original['facts'].values()),
                               list(observation['facts'].values()), rtol=1e-12, atol=1e-12)
    sign = 1 if context.side == 'long' else -1
    rows = context.dataset['bars'][start:end+1]
    close = sign*np.asarray([b['Close'] for b in rows], dtype=float)
    unit = float(np.median([b['High']-b['Low'] for b in rows]))
    floor, roof = np.quantile(close, [.1, .9])
    width = max(float(roof-floor), unit, 1e-8)
    smooth = np.median(np.lib.stride_tricks.sliding_window_view(close, 3), axis=1)
    head = int(np.argmin(smooth))+1
    if observation['head'] != start+head:
        raise ValueError('Stored directed head belongs to another measurement')
    if observation['posthead_context'] != [start+head+1, end]:
        raise ValueError('Stored post-head bounds no longer match')
    prominence = max(.15*width, .75*unit)
    lows = find_peaks(-smooth, distance=4, prominence=prominence)[0]+1
    selected = [int(i) for i in lows if i > head]
    levels = [float(smooth[i-1]) for i in selected]
    pairs = [dict(first=start+i, second=start+j,
                  normalized_order=float((smooth[j-1]-smooth[i-1])/width*(end-start)/(j-i)))
             for k, i in enumerate(selected) for j in selected[k+1:]]
    value = float(np.median([p['normalized_order'] for p in pairs])) if pairs else None
    augmented = deepcopy(observation)
    augmented['facts'] = {**augmented['facts'], FEATURE: value}
    facts = dict(value=value, observation=augmented, head=start+head,
                 troughs=[start+i for i in selected], directed_median3_levels=levels,
                 pairwise_orders=pairs, original_width=width, original_unit=unit,
                 original_prominence=prominence, original15_unchanged=True,
                 reason=None if pairs else 'fewer_than2_existing_posthead_troughs',
                 shoulder_coordinates='not_inferred',
                 scope='One temporal-order fact, not PT binding, whole shoulders, grade or entry.')
    return ModuleResult('lk', context.key, VERSION,
                        'measured' if pairs else 'missing_evidence', facts,
                        dict(measurement=[start, end], head_support=[start+head-1, start+head+1])).validate(context)
