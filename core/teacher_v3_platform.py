"""Causal price bands and separately confirmed pre-squeeze retests."""

from pandas import DataFrame

from core.analyzer.structure_cycles import SCALES, confirmed_swings
from core.teacher_v3 import resolve_terminal_balance_roles
from core.teacher_v3_momentum import BREAKS, active_phase, band_events, contact_roles
from core.teacher_v3_release import confirmation_clock, historical_levels
from core.types import AnalyzerConfig


def prior_band_paths(bars, snapshots, visible_start, prior, direction):
    by_band = {}
    for watch in snapshots:
        if not 5 <= watch < len(bars):
            continue
        for level in historical_levels(bars, watch, direction).values():
            span = tuple(level['band'])
            if span not in by_band:
                contacts = band_events(bars, level['band'], visible_start, prior, direction)
                if not contacts:
                    continue
                by_band[span] = {'band': level['band'], 'contacts': contacts, 'sources': []}
            by_band[span]['sources'].append(
                {'prior_to_bar': watch, 'witnesses': level['witnesses']})
    return {f'P{i}': data for i, data in enumerate(by_band.values(), 1)}


def candidate_for(timeline, observed, structure_onset, direction):
    """Propose a recent, measured path without assigning teacher sufficiency."""
    if observed['phase'] != 'first_outside_close':
        return None
    reset, visits = active_phase(timeline)
    if reset is None:
        return None
    if structure_onset is None:
        origin = 'below' if direction == 'long' else 'above'
        if (reset['role'] == 'crossed_and_returned' and reset['side_before'] == origin
                and reset['origin_side_closed_beyond'] and len(visits) >= 2):
            return {'case': 'returned_after_overrun', 'reset': reset['span'],
                    'retests': [row['span'] for row in visits]}
        return None

    current_visits = [row for row in visits if row['span'][0] >= structure_onset]
    if (reset['role'] != 'through_toward_origin' or reset['span'][-1] >= structure_onset
            or not current_visits):
        return None
    reset_start = reset['span'][0]
    earlier_changes = [row['span'][-1] for row in timeline['contacts'].values()
                       if row['role'] in BREAKS and row['span'][-1] < reset_start]
    earlier_changes.extend(row['bar'] for row in timeline['gap_skips'] if row['bar'] < reset_start)
    before = max(earlier_changes, default=timeline['first'] - 1)
    old_visits = [row['span'] for row in timeline['contacts'].values()
                  if before < row['span'][0] < reset_start and row['role'] == 'opposite_side_return']
    if not old_visits:
        return None
    return {'case': 'prior_opposite_side_reference', 'old_visits': old_visits, 'reset': reset['span'],
            'current_visits': [row['span'] for row in current_visits]}


def evaluate_paths(bars, paths, direction, evidence_end, observed_bar, structure_onset):
    roles, causal = {}, {}
    for name, path in paths.items():
        first = max(0, min(event['span'][0] for event in path['contacts'].values()) - 1)
        band = path['band']
        roles[name] = contact_roles(bars, band, first, observed_bar - 1, direction)
        if first > evidence_end:
            continue
        history = (roles[name] if evidence_end == observed_bar - 1
                   else contact_roles(bars, band, first, evidence_end, direction))
        observed = confirmation_clock(bars, band, [observed_bar, observed_bar], direction)['bars'][0]
        candidate = candidate_for(history, observed, structure_onset, direction)
        if candidate is not None:
            causal[name] = {'band': band, **candidate}
    return roles, causal


def group_retests(bars, contacts, end, direction):
    """Separate two contact runs only when their intervening turn was confirmed."""
    side = 'low' if direction == 'long' else 'high'
    frame = DataFrame(bars[:end + 1])
    turns = [confirmed_swings(frame, scale)[0] for scale in SCALES]
    groups, witnesses = [[contacts[0]]], []
    for left, right in zip(contacts, contacts[1:]):
        per_scale = [
            {bar: confirmed for bar, role, confirmed in options
             if role == side and left[1] < bar <= confirmed < right[0]}
            for options in turns
        ]
        if not any(per_scale):
            groups[-1].append(right)
            continue
        common = set.intersection(*(set(options) for options in per_scale))
        if not common:
            return None, []
        turn = max(common)
        witnesses.append({'turn': turn, 'confirmed_by_scale': dict(zip(
            (str(scale) for scale in SCALES), (options[turn] for options in per_scale)))})
        groups.append([right])
    return groups, witnesses


def analyse_platforms(bars, direction, structure):
    """Generate both reference paths without teacher grades or coordinates."""
    observed = bars[-1]['id']
    clock = resolve_terminal_balance_roles(bars, direction)
    candidates = clock['candidates'].values()
    chosen = max(candidates, key=lambda item: item['boundary_contrast'], default=None)
    old_reference_paths = {}
    if structure is not None:
        start = structure[0]
        paths = prior_band_paths(bars, (start, observed - 12), max(0, start - 90), observed - 1, direction)
        _, old_reference_paths = evaluate_paths(bars, paths, direction, observed - 1, observed, start)
    review = {'observation': observed, 'structure': structure, 'old_reference_paths': old_reference_paths,
              'prior_retest_groups': [], 'ambiguous_sequences': []}
    if clock['action'] != observed or not chosen:
        return review

    end = chosen['balance'][0] - 1
    review['prior_test_cutoff'] = end
    paths = prior_band_paths(bars, (observed - 40, observed - 24, observed - 12),
                             max(0, observed - 130), observed - 1, direction)
    _, overrun_paths = evaluate_paths(bars, paths, direction, end, observed, None)
    families = {}
    for path in overrun_paths.values():
        bands = path['retests']
        groups, separators = group_retests(bars, bands, end, direction)
        if groups is None:
            review['ambiguous_sequences'].append(path)
        elif len(groups) >= 2:
            key = (tuple(path['reset']), tuple(tuple(map(tuple, group)) for group in groups))
            family = families.setdefault(key, {'overrun': path['reset'], 'retests': groups,
                                               'separating_turns': separators, 'band_variants': []})
            family['band_variants'].append(path['band'])
    review['prior_retest_groups'] = list(families.values())
    return review


def reference_alternatives(bars, direction, main, *, measured=None):
    start, end = main
    observed = bars[-1]['id']
    if end != observed:
        raise ValueError('this comparison requires the structure through the observed ruler end')
    if measured is None:
        measured = analyse_platforms(bars, direction, main)
    groups = {}
    for path in measured['old_reference_paths'].values():
        key = tuple(map(tuple, path['old_visits']))
        group = groups.setdefault(key, {'role': 'earlier', 'prior_contacts': path['old_visits'],
                                        'band_details': []})
        group['band_details'].append({name: path[name] for name in ('band', 'reset', 'current_visits')})
    paths = prior_band_paths(bars, (start, observed - 12), max(0, start - 90), observed - 1, direction)
    for path in paths.values():
        band = path['band']
        observation = confirmation_clock(bars, band, [observed, observed], direction)['bars'][0]
        if observation['phase'] != 'first_outside_close':
            continue
        timeline = contact_roles(bars, band, start, observed - 1, direction)
        _, active = active_phase(timeline)
        if not active or list(timeline['contacts'].values())[-1]['role'] == 'unbounded_contact':
            continue
        visits = [row['span'] for row in active]
        tested, separated = group_retests(bars, visits, observed - 1, direction)
        if tested and len(tested) >= 2:
            key = ('current', tuple(map(tuple, visits)))
            group = groups.setdefault(key, {'role': 'current', 'test_groups': tested,
                                            'separators': separated, 'band_details': []})
            group['band_details'].append({'band': band})
    return {f'P{i}': item for i, item in enumerate(groups.values(), 1)}


def earlier_platform_evidence(bars, direction, structure, measured):
    if not structure or structure[1] != bars[-1]['id'] or not measured['old_reference_paths']:
        return None
    alternatives = reference_alternatives(bars, direction, structure, measured=measured)
    current = [item for item in alternatives.values() if item['role'] == 'current']
    prior = [item for item in alternatives.values() if item['role'] == 'earlier']
    required = AnalyzerConfig().pt_min_touch_count
    current_missing_tests = current and all(len(item['test_groups']) < required for item in current)
    if not prior or not current_missing_tests:
        return None
    return {'relation': 'earlier_reference_required', 'test_minimum': required,
            'current': current, 'prior': prior, 'scope': structure}
