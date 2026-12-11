"""Optional clock-distance readout from an already closed price-event receipt.

Current observations always win, even if stale or negative. Missing current
evidence can use a still-unreturned prior binding in its original capped window.
This does not change the event ledger, choose an entry or certify any PT grade.
"""
from copy import deepcopy
import math
import statistics
from .contracts import Context, ModuleResult, digest
from .price_bound_events_v2 import VERSION as EVENT_VERSION

MODES = ('current_only', 'current_or_valid_prior')
VERSION = 'current_or_valid_prior_bound_distance17_v1'
EPS = 1e-9


def _header(context, observation, events):
    if context.parent is not None or context.launch is not None:
        raise ValueError('Expected parent/launch cannot enter readout')
    if context.at < 40 or len(context.dataset['bars']) != context.at + 1:
        raise ValueError('Exact closed prefix with forty prior bars required')
    if (observation['at'], observation['side'], observation['context_key']) != (
            context.at, context.side, context.key):
        raise ValueError('Current observation belongs to another prefix')
    if set(observation) - {'at', 'side', 'status', 'context_key', 'facts', 'spans'}:
        raise ValueError('Ungraded original market observation required')
    forbidden = {'reference', 'grade', 'grades', 'label', 'labels', 'target',
                 'targets', 'case_id', 'split', 'expected_clock', 'expected_parent'}
    if forbidden.intersection(observation['facts']) or forbidden.intersection(events['facts']):
        raise ValueError('Labels and reference context cannot enter market readout')
    if (events['algorithm'], events['context_key'], events['grade']) != (
            EVENT_VERSION, context.key, None):
        raise ValueError('Exact ungraded explicit-contact event receipt required')
    facts = events['facts']
    if (facts['input_sha'], facts['assessment_at'], facts['side']) != (
            digest(context.dataset), context.at, context.side):
        raise ValueError('Event input/cutoff/direction mismatch')
    value = observation['facts']['value']
    if (value is not None) != (observation['status'] == 'measured'):
        raise ValueError('Observed zero and missing evidence must remain distinct')
    if value is not None and (isinstance(value, bool) or not math.isfinite(value)):
        raise ValueError('Finite current value required')


def _candidate(context, obj, unit):
    """Validate binding identity; exclude inactive hypotheses without relabeling."""
    at = context.at
    parent = obj['parent']
    binding = obj['binding_at']
    band = obj['band']
    pivots = obj['pivots']
    if obj['side'] != context.side or not 0 <= parent[0] <= parent[1] < binding <= at:
        raise ValueError('Object direction/parent/binding mismatch')
    if (len(band) != 2 or not all(math.isfinite(v) for v in (*band, obj['center']))
            or not band[0] < obj['center'] < band[1]
            or len(pivots) < 3 or pivots != sorted(set(pivots))
            or not all(parent[0] <= p <= parent[1] for p in pivots)):
        raise ValueError('Original band/three-pivot identity required')
    prefix = Context.freeze(context.dataset, parent[1], context.side)
    binding_context = Context.freeze(context.dataset, binding, context.side)
    identity = {k: obj[k] for k in
                ('side', 'parent', 'band', 'center', 'pivots', 'reaction_prefix_sha')}
    if (obj['reaction_prefix_sha'] != digest(prefix.dataset)
            or obj['binding_context_key'] != binding_context.key
            or obj['object_id'] != digest(identity)):
        raise ValueError('Prior object must belong to this exact market prefix')
    v = obj['landmarks'].get('center')
    if not v or binding == at:
        return None
    first = v['first_directional_reach']
    close = v['first_close_beyond']
    if (first is None or close is None or not parent[1] < first <= close <= at
            or not 1 <= at - first + 1 <= 3
            or v['first_reach_overlaps_raw_parent']
            or not v['within_first3'] or v['expired_first3']
            or v['age_from_first_directional_reach'] != at - first + 1
            or any(close <= r <= at for r in v['close_returns'])):
        return None
    sign = 1 if context.side == 'long' else -1
    distance = sign * (context.dataset['bars'][-1]['Close'] - obj['center'])
    # Event calculations use object-band units with the existing 1e-9 grid.
    if round(distance / (band[1] - band[0]), 9) <= EPS:
        return None
    return dict(object_id=obj['object_id'], binding_at=binding,
                parent=deepcopy(parent), band=deepcopy(band),
                center=obj['center'], pivots=deepcopy(pivots),
                reaction_prefix_sha=obj['reaction_prefix_sha'],
                binding_context_key=obj['binding_context_key'],
                first_directional_reach=first, first_close_beyond=close,
                value=float(distance / unit),
                first_range_contact=v['first_range_contact'])


def assess(context, observation, events, mode):
    if mode not in MODES:
        raise ValueError('Explicit frozen readout factor required')
    _header(context, observation, events)
    value = observation['facts']['value']
    facts = dict(value=value, origin='current' if value is not None else 'missing',
                 mode=mode, current_observation_sha=digest(observation),
                 eligibility_certified=False, PT_grade_certified=False,
                 first_launch_certified=False, selection=None,
                 scope='Numerical clock distance only; no certified entry or grade.')
    spans = deepcopy(observation['spans'])
    if value is not None:
        facts['current_facts'] = deepcopy(observation['facts'])
    elif mode == 'current_or_valid_prior':
        prior = context.dataset['bars'][context.at-40:context.at]
        unit = max(float(statistics.median(b['High'] - b['Low'] for b in prior)), 1e-8)
        choices = [v for obj in events['facts']['hypotheses']
                   if (v := _candidate(context, obj, unit)) is not None]
        facts['eligible_prior_objects'] = len(choices)
        if choices:
            sign = 1 if context.side == 'long' else -1
            chosen = min(choices, key=lambda v: (
                round(abs(v['value']), 9), -v['pivots'][-1], sign*v['center'],
                -v['binding_at'], v['object_id']))
            facts.update(value=chosen['value'], origin='valid_prior_binding',
                         prior40_unit=unit, selection=chosen)
            # Parent is the carried object's original parent, never today's
            # unrelated missing-source parent. The current binding stays absent.
            spans = dict(parent=chosen['parent'],
                         normalization=[context.at-40, context.at-1],
                         prior_binding=[chosen['binding_at'], chosen['binding_at']])
    return ModuleResult('pt', context.key, VERSION,
                        'missing_evidence' if facts['value'] is None else 'measured',
                        facts, spans).validate(context)
