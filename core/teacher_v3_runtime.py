"""Deterministic V3 inference on frozen hourly bars."""

import pandas as pd

from core.analyzer.scorer import diagnose_structure_span, run_full_analysis
from core.teacher_v3 import resolve_terminal_balance_roles, validate_input
from core.teacher_v3_context import elevated_context
from core.teacher_v3_momentum import momentum_evidence
from core.teacher_v3_platform import analyse_platforms, earlier_platform_evidence
from core.teacher_v3_release import (
    closed_retest_sequence, episode_candidates, pre_observation_paths, retest_after_episode,
)
from core.teacher_v3_structure import measured_patterns, preceding_rejection, select_structure
from core.teacher_v3_terminal import review_terminal_balance


VERSION = 'V3'


def review_release(facts):
    episodes = facts['episodes']
    if not episodes:
        return {'status': 'no_located_episode'}
    retests = {name: retest_after_episode(episode) for name, episode in episodes.items()}
    if len(episodes) == 1:
        selected = next(iter(episodes))
        return {'status': 'single_candidate', 'selected': selected, 'measurement': retests[selected]}
    if all(item['retest_and_adjustment_present'] is None for item in retests.values()):
        return {'status': 'no_measurable_retest_conclusion', 'candidates': list(episodes)}
    return {'status': 'ambiguous_candidates', 'candidates': list(episodes)}


def scoped_contour(bars, direction, structure):
    patterns = measured_patterns(bars, direction)
    main, rear = structure['main'], structure['rear']
    evidence = {}
    if main:
        prior = preceding_rejection(bars, direction, main, patterns['early_steep'])
        if prior:
            evidence['early_steep'] = prior
        tail = [item for item in patterns['tail_direct_up'].values() if main[0] <= item['window'][0]]
        if tail:
            evidence['tail_direct_up'] = max(tail, key=lambda item: item['geometry_priority'])
    if rear:
        matches = [item for item in patterns['split_contour'].values()
                   if item['right_context'][0] <= rear[0] <= item['right_context'][1]]
        if len(matches) == 1:
            evidence['split_contour'] = matches[0]
    return evidence


def scoped_momentum(bars, direction):
    if direction in ('long', 'short'):
        return momentum_evidence(bars, direction)
    # A phase-conditioned historical statement can be measurable even though
    # the observed candle supplies no new actionable trade direction.
    candidates = [momentum_evidence(bars, side) for side in ('long', 'short')]
    supported = [item for item in candidates if item and item['claim']['strength'] is not None]
    return supported[0] if len(supported) == 1 else None


def terminal_sequence(bars, momentum):
    if not momentum or momentum['claim']['event'] != 'launch':
        return None
    last = bars[-1]['id']
    if momentum['parent']['departure_bar'] != last:
        return None
    direction = momentum['direction']
    measured = resolve_terminal_balance_roles(bars, direction)
    candidates = measured['candidates'].values()
    best = max(candidates, key=lambda item: item['boundary_contrast'], default=None)
    if not best:
        return None
    start, end = best['balance']
    if not 0 < start <= end < last:
        return None
    return {'direction': direction, 'observed_bar': last, 'squeeze': best,
            'intervening_bars': list(range(end + 1, last)),
            'local_release': review_terminal_balance(bars, (start, end), direction)}


def terminal_retest(bars, direction, facts):
    observed = facts['observed']
    candidates = {name: {
        band: closed_retest_sequence(bars, path['band'], episode['bar'], observed, direction)
        for band, path in episode['paths'].items()
    } for name, episode in facts['episodes'].items()}
    if candidates and all(paths and all(row['terminal_contact_after_separation_and_recovery']
                                       for row in paths.values()) for paths in candidates.values()):
        return {'claim': {'retest_role': 'old_structure_reaction'}, 'direction': direction,
                'facts': {'observed_bar': observed, 'confirmed_retest_reaction_bar': observed},
                'candidates': candidates}
    return None


def analyze(frozen, direction='auto'):
    dataset = validate_input(frozen)
    bars = dataset['bars']
    frame = pd.DataFrame(bars).set_index('time')
    frame.index = pd.to_datetime(frame.index)
    frame = frame[['Open', 'High', 'Low', 'Close', 'Volume']]
    observed_direction = direction
    if direction == 'auto':
        probe = run_full_analysis(frame, dataset['symbol'], market=dataset['market'], direction='auto')
        observed_direction = probe.analysis_direction
    if observed_direction in ('long', 'short'):
        structure = select_structure(frozen, observed_direction)
    else:
        alternatives = {side: select_structure(frozen, side) for side in ('long', 'short')}
        long, short = alternatives['long'], alternatives['short']
        structure = {'main': long['main'] if long['main'] == short['main'] else None,
                     'rear': long['rear'] if long['rear'] == short['rear'] else None,
                     'directional_alternatives': {side: {key: value[key] for key in ('main', 'rear')}
                                                  for side, value in alternatives.items()}}
    result = {'version': VERSION, 'input_sha256': frozen['sha256'], 'direction_requested': direction,
              'direction': observed_direction, 'cutoff': dataset['cutoff'], 'structure': structure,
              'notification_eligible': False,
              'grades': {name + '_grade': '待定' for name in ('dl', 'pt', 'lk', 'sf', 'ty', 'dn')}}
    momentum = scoped_momentum(bars, observed_direction)
    insufficient = momentum and momentum['claim']['grade'] == 'C'
    if momentum:
        result['momentum_evidence'] = momentum
    sequence = terminal_sequence(bars, momentum)
    if sequence:
        result['terminal_sequence'] = sequence
    platform_direction = sequence['direction'] if sequence else observed_direction
    if platform_direction in ('long', 'short') and len(bars) >= 46:
        platform_structure = structure['main']
        if not platform_structure and 'directional_alternatives' in structure:
            platform_structure = structure['directional_alternatives'][platform_direction]['main']
        platforms = analyse_platforms(bars, platform_direction, platform_structure)
        result['platform_evidence'] = platforms
        prior_reference = earlier_platform_evidence(bars, platform_direction, platform_structure, platforms)
        if prior_reference:
            platforms['earlier_reference'] = prior_reference
    if observed_direction in ('long', 'short') and len(bars) >= 30:
        episode_facts = episode_candidates(bars, observed_direction, pre_observation_paths(bars, observed_direction))
        retest = terminal_retest(bars, observed_direction, episode_facts)
        if retest:
            result['retest_evidence'] = retest
    if insufficient:
        result['grades']['dn_grade'] = 'C'
    if observed_direction in ('long', 'short') and (structure['main'] or structure['rear']):
        result['contour_evidence'] = scoped_contour(bars, observed_direction, structure)
    if not structure['main']:
        return result

    if observed_direction not in ('long', 'short'):
        measurements = [diagnose_structure_span(frame, *structure['main'], market=dataset['market'], direction=side)
                        for side in ('long', 'short')]
        first, second = measurements
        for dim in ('dl', 'lk', 'ty'):
            key = dim + '_result'
            if first['components'][key] == second['components'][key]:
                result.setdefault('components', {})[key] = first['components'][key]
                result['grades'][dim + '_grade'] = first['conditional_grades'][dim + '_grade']
        return result

    measured = diagnose_structure_span(frame, *structure['main'], market=dataset['market'],
                                       direction=observed_direction)
    if context := elevated_context(bars, observed_direction, structure['main']):
        result['contour_evidence']['context_review'] = {'status': 'measured_context', **context}
    result['release_review'] = review_release(episode_facts)
    result['components'] = measured['components']
    result['grades'] = measured['conditional_grades']
    sf = result['components']['sf_result']
    if sf and sf['release_evidence_required']:
        result['grades']['sf_grade'] = '待定'
        sf.update(score='待定', pending=True, passed=False)
    if insufficient:
        result['grades']['dn_grade'] = 'C'
        dn = result['components']['dn_result']
        if dn:
            dn.update(score='C', passed=False, pending=False)
            dn['reasoning'] = [*dn.get('reasoning', []), '已核同一价带与观察K，本根实体推进不足']
    return result
