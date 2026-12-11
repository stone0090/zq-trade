"""Review archived judgments against a frozen GT ledger without running inference."""

import argparse
from collections import Counter
from contextlib import closing
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
import sqlite3
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.audit_gt_library import evaluation_target_kind
from web.services.gt_context import digest


DL_COUNTS = {
    'inclusive_bar_count',
    'index_distance_to_observation',
    'teacher_box_inclusive_hour_count',
    'teacher_box_prelaunch_bar_count',
    'narrow_window_count_with_inclusive_endpoints',
}
TY_COUNTS = {'teacher_selected_entry_consolidation_bars', 'teacher_selected_prelaunch_consolidation_count'}
DN_STRENGTH = {
    'teacher_accepts_post_gap_body_as_qualifying_momentum',
    'observed_launch_momentum_accepted',
    'teacher_confirms_strong_observed_launch',
}
DN_RETEST = 'teacher_recognizes_clear_pullback_reaction_on_observed_candle'
SF_POST_RELEASE_RETEST = 'teacher_required_post_release_retest_and_adjustment_present_at_close'
SF_TERMINAL_MOTION = 'slightly_ascending_ty_is_full_release'
CONTOUR_FEATURES = {
    'early_contour_has_steep_moves': 'early_steep',
    'combined_window_has_material_contour_split': 'split_contour',
    'teacher_marks_tail_direct_upswing_as_contour_weakness': 'tail_direct_up',
}
CHANNELS = ('DL', 'PT', 'LK', 'SF', 'TY', 'DN')


def outcome(status, reason, value=None, selected_span=None):
    return {'status': status, 'reason': reason, 'value': value, 'selected_span': selected_span}


def compare_value(expected, value, span=None):
    match = type(expected) is type(value) and expected == value
    return outcome('match' if match else 'mismatch', 'value_agrees' if match else 'wrong_value', value, span)


def valid_id(value, bars):
    return type(value) is int and 0 <= value < len(bars) and bars[value]['id'] == value


def valid_span(span, bars):
    return (isinstance(span, list) and len(span) == 2 and all(valid_id(bar, bars) for bar in span)
            and span[0] <= span[1])


def scope_options(target, bars):
    if 'allowed_spans' in target:
        candidates = target['allowed_spans']
    else:
        candidates = [target.get('required_span', target.get('bar_ids'))]
    if not candidates or not all(valid_span(span, bars) for span in candidates):
        return []
    return candidates


def compare_span(target, span, bars):
    allowed = scope_options(target, bars)
    if not allowed:
        return outcome('unresolved', 'teacher_span_not_verified')
    if span is None:
        return outcome('unresolved', 'prediction_span_missing')
    if not valid_span(span, bars):
        return outcome('mismatch', 'invalid_or_post_cutoff_span', selected_span=span)
    if span not in allowed:
        return outcome('mismatch', 'wrong_span', selected_span=span)
    return None


def score_target(dimension, target, prediction, bars):
    """Compare only a prediction whose input and source scope have already been authenticated."""
    key, expected = target['property'], target['expected']
    claim = prediction.get('claim')
    if not claim or all(value is None for value in claim.values()):
        if prediction.get('conflict'):
            return outcome('unresolved', 'prediction_rejected_by_validator', prediction['conflict'])
        return outcome('unresolved', 'prediction_missing')

    if isinstance(expected, str):
        if claim.get('grade') is None:
            return outcome('unresolved', 'explicit_grade_not_emitted')
        if dimension == 'TY':
            span = claim.get('balance')
            issue = compare_span(target, span, bars)
            return issue or compare_value(expected, claim['grade'], span)
        if dimension == 'DN' and prediction.get('facts', {}).get('observed_bar') == bars[-1]['id']:
            if key == 'teacher_explicit_momentum_grade_on_second_closed_bar':
                if claim.get('event') is None:
                    return outcome('unresolved', 'event_role_not_emitted')
                if claim['event'] != 'continuation':
                    return outcome('mismatch', 'wrong_event_role', claim['event'])
            return compare_value(expected, claim['grade'])
        return outcome('unresolved', 'grade_scope_not_verified')

    if dimension == 'DL':
        return score_dl(key, target, claim, bars)
    if dimension == 'PT' and key == 'lower_platform_with_overshoot_and_later_retests_accepted':
        return score_lower_platform(claim, bars)
    if dimension == 'LK' and key in CONTOUR_FEATURES:
        return score_contour(CONTOUR_FEATURES[key], target, prediction, bars)
    if dimension == 'LK' and key == 'right_upper_location_contour_requirement_met':
        span = claim.get('window')
        issue = compare_span(target, span, bars)
        return issue or outcome('unresolved', 'higher_scale_contour_not_verified', selected_span=span)
    if dimension == 'TY':
        return score_ty(key, target, claim, bars)
    if dimension == 'SF' and key == SF_POST_RELEASE_RETEST:
        return score_sf_post_release_retest(target, claim, prediction.get('facts', {}), bars)
    if dimension == 'SF' and key == SF_TERMINAL_MOTION:
        span = claim.get('span')
        if issue := compare_span(target, span, bars):
            return issue
        facts = prediction.get('facts', {})
        if (span[-1] >= bars[-1]['id'] or facts.get('observed_bar') != bars[-1]['id']
                or facts.get('reviewed_last_bar') != span[-1]):
            return outcome('unresolved', 'terminal_motion_uses_wrong_observation_context', selected_span=span)
        motion = claim.get('terminal_motion')
        if motion == 'local_balance':
            return compare_value(expected, False, span)
        if motion == 'full_release':
            return compare_value(expected, True, span)
        if motion == 'distinct_partial_release':
            return outcome('mismatch', 'teacher_terminal_balance_wrongly_split', motion, span)
        return outcome('unresolved', 'terminal_motion_not_resolved', selected_span=span)
    if dimension == 'DN':
        if key == DN_RETEST and target.get('bar_ids') != [bars[-1]['id']]:
            return outcome('unresolved', 'teacher_retest_observation_not_bound')
        return score_dn(key, expected, claim, prediction.get('facts', {}), bars)
    return outcome('unresolved', 'property_adapter_missing')


def score_sf_post_release_retest(target, claim, facts, bars):
    reference = target.get('teacher_release_reference') or {}
    release = reference.get('bar')
    band_bounds = reference.get('band')
    direction = reference.get('direction')
    observed = bars[-1]['id']

    def valid_band(band):
        return (isinstance(band, list) and len(band) == 2
                and all(type(price) in (float, int) and isfinite(price) for price in band)
                and 0 < band[0] <= band[1])

    if (target.get('bar_ids') != [observed] or not valid_id(release, bars) or release >= observed
            or not valid_band(band_bounds) or direction not in ('long', 'short')):
        return outcome('unresolved', 'teacher_release_reference_not_bound')
    if facts.get('observed_bar') != observed or facts.get('direction') != direction:
        return outcome('unresolved', 'release_retest_observation_not_bound')
    selected = claim.get('release_bar')
    if selected is None:
        return outcome('unresolved', 'release_episode_not_judged')
    if not valid_id(selected, bars) or selected != release:
        return outcome('mismatch', 'wrong_parent_release_for_retest', selected)
    bands = claim.get('reference_bands')
    if not isinstance(bands, list) or not bands or not all(valid_band(band) for band in bands):
        return outcome('unresolved', 'release_retest_band_missing')
    if not any(lo <= band_bounds[0] <= band_bounds[1] <= hi for lo, hi in bands):
        return outcome('mismatch', 'wrong_price_band_for_retest', bands)
    release_close = bars[release]['Close']
    sign, edge = (1, 1) if direction == 'long' else (-1, 0)
    if any(sign * (release_close - band[edge]) <= 0 for band in bands):
        return outcome('unresolved', 'selected_release_not_beyond_retest_band')
    if claim.get('retest_and_adjustment_present') is not False:
        return outcome('unresolved', 'adjustment_adequacy_not_verified')
    if any(bar['Low'] <= hi and bar['High'] >= lo
           for bar in bars[release + 1:] for lo, hi in bands):
        return outcome('unresolved', 'touch_present_adjustment_not_verified')
    return compare_value(target['expected'], False, [release, observed])


def score_dl(key, target, claim, bars):
    rear = key == 'teacher_selected_rear_window_is_77_and_insufficient_alone'
    below_minimum = key == 'teacher_measured_structure_below_standard_minimum'
    if key not in DL_COUNTS and not (rear or below_minimum):
        return outcome('unresolved', 'property_adapter_missing')
    span = claim.get('rear' if rear else 'main')
    issue = compare_span(target, span, bars)
    if issue:
        return issue
    count = span[1] - span[0] + 1
    # These two propositions concern the standard 90-hour entry. Their selected ranges
    # must match before the length condition, so a different short segment cannot pass.
    if rear or below_minimum:
        value = count < 90
    else:
        value = count
    return compare_value(target['expected'], value, span)


def score_lower_platform(claim, bars):
    reference, anchor = claim.get('reference'), claim.get('anchor')
    if reference is None or anchor is None:
        return outcome('unresolved', 'platform_reference_or_anchor_missing')
    if not valid_span(reference, bars) or not valid_id(anchor, bars) or not reference[0] <= anchor <= reference[1]:
        return outcome('mismatch', 'anchor_outside_platform_reference', anchor, reference)
    relation = claim.get('relation')
    if relation is None:
        return outcome('unresolved', 'platform_relation_not_emitted', selected_span=reference)
    if relation != 'lower_earlier_and_retest':
        return outcome('mismatch', 'wrong_platform_relation', relation, reference)
    return outcome('unresolved', 'teacher_platform_precise_scope_not_verified', relation, reference)


def score_contour(feature, target, prediction, bars):
    required = target.get('required_witnesses', [])
    if not required or not all(valid_id(index, bars) for index in required):
        return outcome('unresolved', 'teacher_contour_witness_not_verified')
    observation = (prediction.get('observations') or {}).get(feature) or {}
    span = observation.get('witness') or prediction['claim'].get('window')
    if span is None:
        return outcome('unresolved', 'prediction_span_missing')
    if not valid_span(span, bars) or not all(span[0] <= index <= span[1] for index in required):
        return outcome('mismatch', 'teacher_contour_witness_outside_prediction', selected_span=span)
    state = observation.get('state')
    if observation.get('witness') is None or state not in ('yes', 'no'):
        return outcome('unresolved', 'contour_feature_not_resolved', selected_span=span)
    value = state == 'yes'
    if value != target['expected']:
        return compare_value(target['expected'], value, span)
    issue = compare_span(target, span, bars)
    return issue or compare_value(target['expected'], value, span)


def score_ty(key, target, claim, bars):
    gap = key == 'intervening_bars_between_teacher_consolidation_and_launch'
    if key not in TY_COUNTS and not gap:
        return outcome('unresolved', 'property_adapter_missing')
    span = claim.get('balance')
    issue = compare_span(target, span, bars)
    if issue:
        return issue
    push = claim.get('push')
    teacher_push = target.get('observed_launch_bar_id')
    if push is not None and (not valid_id(push, bars) or push <= span[1]):
        return outcome('mismatch', 'invalid_action_order', selected_span=span)
    if teacher_push is not None and push != teacher_push:
        status = 'unresolved' if push is None else 'mismatch'
        return outcome(status, 'action_not_bound', selected_span=span)
    if gap and teacher_push is None:
        return outcome('unresolved', 'teacher_action_not_verified', selected_span=span)
    value = push - span[1] - 1 if gap else span[1] - span[0] + 1
    return compare_value(target['expected'], value, span)


def score_dn(key, expected, claim, facts, bars):
    if facts.get('observed_bar') != bars[-1]['id']:
        return outcome('unresolved', 'observed_candle_not_bound')
    if key == 'teacher_discussed_actual_completed_launch_at_frozen_cutoff':
        if claim.get('event') is None:
            return outcome('unresolved', 'launch_not_judged')
        return compare_value(expected, claim['event'] == 'launch')
    if key in DN_STRENGTH:
        if claim.get('event') in ('continuation', 'unrelated'):
            return outcome('mismatch', 'wrong_event_role', claim['event'])
        if claim.get('event') != 'launch' or claim.get('strength') not in ('qualifying', 'insufficient'):
            return outcome('unresolved', 'launch_strength_not_judged')
        return compare_value(expected, claim['strength'] == 'qualifying')
    if key == DN_RETEST:
        role = claim.get('retest_role')
        if role == 'old_structure_reaction':
            if facts.get('confirmed_retest_reaction_bar') != bars[-1]['id']:
                return outcome('unresolved', 'retest_ownership_or_recovery_not_verified')
            return compare_value(expected, True)
        if role == 'other_price_motion':
            return compare_value(expected, False)
        return outcome('unresolved', 'retest_role_not_judged')
    if key == 'observed_bar_met_case_momentum_condition':
        return outcome('unresolved', 'case_specific_action_references_not_verified')
    return outcome('unresolved', 'property_adapter_missing')


def bound_bars(evidence, claim):
    if evidence['sha256'] != claim['frozen_sha256'] or digest(evidence['dataset']) != evidence['sha256']:
        raise ValueError('original frozen input changed')
    bound = claim['evaluation_input']
    source = evidence['dataset']
    bars = source['bars'][:bound['rows']]
    prefix = {**source, 'cutoff': bound['cutoff'], 'bars': bars}
    if (not bars or len(bars) != bound['rows'] or bars[-1]['time'] != bound['cutoff']
            or digest(prefix) != bound['input_sha256']):
        raise ValueError('teacher evaluation prefix changed')
    return bars


def target_for_scoring(claim):
    target = claim['evaluation_target']
    measured = claim.get('measured_window_input')
    if target['property'] == 'inclusive_bar_count' and 'bar_ids' not in target and measured:
        return {**target, 'bar_ids': [measured['expected_start_bar_id'], measured['expected_end_bar_id']]}
    return target


def archived_sse_matches(raw, expected_answer):
    content = []
    finished = done = False
    try:
        for line in raw.splitlines():
            if not line.startswith(b'data:'):
                continue
            if done:
                return False
            data = line[5:].strip()
            if data == b'[DONE]':
                done = True
                continue
            event = json.loads(data)
            if event.get('error'):
                return False
            for choice in event.get('choices', []):
                if finished or choice.get('index', 0) != 0:
                    return False
                reason = choice.get('finish_reason')
                if reason is not None:
                    if reason != 'stop':
                        return False
                    finished = True
                fragment = choice.get('delta', {}).get('content')
                if fragment is not None:
                    content.append(fragment)
        return done and finished and bool(expected_answer) and ''.join(content) == expected_answer
    except (AttributeError, TypeError, ValueError):
        return False


def archived_claim_matches(raw_answer, packet, version, dimension, prediction):
    """Require scored model assertions to come from the archived raw reply."""
    claim = prediction.get('claim')
    observations = prediction.get('observations') or {}
    if claim is None and not observations:
        return True
    try:
        response = json.loads(raw_answer)
        if not packet.get('binding') or response['binding'] != packet['binding']:
            return False
        if 'dimensions' in response:
            return not observations and digest(claim) == digest(response['dimensions'][dimension])
        if dimension == 'DL' and version.startswith('teacher-v3-dl-transition-'):
            spans = {}
            for name in ('main', 'rear'):
                selected = response[name]
                spans[name] = [selected['start'], selected['end']] if selected is not None else None
            return not observations and digest(claim) == digest(spans)
        if dimension == 'LK' and version.startswith('teacher-v3-lk-geometry-'):
            selected_window = {name: response[name] for name in ('window', 'view')}
            if digest(claim) != digest(selected_window):
                return False
            reviewed = {name: {key: value[key] for key in ('state', 'witness', 'reason')}
                        for name, value in observations.items()}
            return digest(reviewed) == digest(response['observations'])
    except (AttributeError, KeyError, TypeError, ValueError):
        return False
    return False


def archived_prediction(directory, claim, dimension, direction):
    input_bytes = (directory / 'input.json').read_bytes()
    result_bytes = (directory / 'result.json').read_bytes()
    request = json.loads(input_bytes)
    result = json.loads(result_bytes)
    assessed = result.get('ty_review') or {}
    packet = request.get('packet') or {}
    binding = claim['evaluation_input']
    origin = 'code' if result.get('origin') == 'code' else 'model'
    source = {'directory': str(directory), 'version': request.get('version'),
              'origin': origin,
              'input_file_sha256': sha256(input_bytes).hexdigest(),
              'result_file_sha256': sha256(result_bytes).hexdigest()}
    if result.get('error') or result.get('done') is False:
        return None, outcome('unresolved', 'archived_result_failed'), source
    if (request.get('input_sha256') != binding['input_sha256']
            or assessed.get('input_sha256') != binding['input_sha256']
            or packet.get('cutoff') != binding['cutoff'] or packet.get('direction') != direction
            or assessed.get('cutoff', binding['cutoff']) != binding['cutoff']
            or assessed.get('direction', direction) != direction):
        return None, outcome('unresolved', 'archived_input_does_not_match'), source
    if not request.get('version') or assessed.get('version') != request['version']:
        return None, outcome('unresolved', 'archived_version_not_bound'), source
    prediction = assessed.get('dimensions', {}).get(dimension, {})
    if origin == 'model':
        raw = directory / 'raw.sse'
        if not raw.is_file():
            return None, outcome('unresolved', 'archived_raw_response_missing'), source
        raw_bytes = raw.read_bytes()
        source['raw_response_sha256'] = sha256(raw_bytes).hexdigest()
        if (result.get('done') is not True or result.get('finish') != 'stop'
                or not archived_sse_matches(raw_bytes, result.get('raw_answer'))):
            return None, outcome('unresolved', 'archived_raw_response_not_verified'), source
        if not archived_claim_matches(result['raw_answer'], packet, request['version'], dimension, prediction):
            return None, outcome('unresolved', 'archived_claim_not_bound_to_raw_response'), source
        if (dimension == 'DN' and 'observed_bar' in prediction.get('facts', {})
                and prediction['facts']['observed_bar'] != packet.get('observed_bar')):
            return None, outcome('unresolved', 'archived_observation_not_bound_to_request'), source
    return prediction, None, source


def review(database, ledger_path, plan_path):
    raw_ledger = ledger_path.read_bytes()
    ledger = json.loads(raw_ledger)
    plan = json.loads(plan_path.read_text())
    ledger_sha = sha256(raw_ledger).hexdigest()
    if plan['ledger_sha256'] != ledger_sha:
        raise ValueError('archive plan was prepared for a different ledger')
    archives = {(item['stock_id'], item['dimension']): Path(item['directory']) for item in plan['archives']}
    if len(archives) != len(plan['archives']):
        raise ValueError('duplicate archives for one target')
    items = []
    with closing(sqlite3.connect(database.resolve().as_uri() + '?mode=ro', uri=True)) as db:
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA query_only=ON')
        db.execute('BEGIN')
        for row in ledger['rows']:
            qualified = {key: value for key, value in row['dimensions'].items() if value['status'] == '高可信'}
            if not qualified:
                continue
            sid = row['stock_id']
            stock, = db.execute('SELECT score_card_json FROM stocks WHERE id=? AND is_gt_sample=1', (sid,))
            label, = db.execute('SELECT * FROM labels WHERE stock_id=?', (sid,))
            context, = db.execute('SELECT review_json FROM gt_context_reviews WHERE stock_id=?', (sid,))
            if digest(dict(label)) != row['label_sha256'] or digest(json.loads(context[0])) != row['review_sha256']:
                raise ValueError('original teacher context or label no longer matches')
            evidence = json.loads(stock[0])['input_evidence']
            for dimension, detail in qualified.items():
                if dimension not in CHANNELS:
                    raise ValueError('unsupported GT dimension')
                claim = detail['verified_claim']
                target = claim['evaluation_target']
                if target.get('held_out') is not False:
                    raise ValueError('independent targets cannot be scored through retrospective archives')
                kind = evaluation_target_kind(target)
                bars = bound_bars(evidence, claim)
                directory = archives.pop((sid, dimension), None)
                source = None
                if directory is None:
                    verdict = outcome('unresolved', 'no_archived_prediction')
                else:
                    prediction, issue, source = archived_prediction(directory, claim, dimension, row['teacher_direction'])
                    verdict = issue or score_target(dimension, target_for_scoring(claim), prediction, bars)
                items.append({'stock_id': sid, 'symbol': row['symbol'], 'dimension': dimension,
                              'target': target['property'], 'target_kind': kind,
                              'archive': source, **verdict})
    if archives:
        raise ValueError('plan refers to a target outside the current GT denominator')
    by_origin = {}
    by_target_kind = {}
    for item in items:
        origin = (item['archive'] or {}).get('origin', 'no_archive')
        by_origin.setdefault(origin, Counter())[item['status']] += 1
        by_target_kind.setdefault(item['target_kind'], Counter())[item['status']] += 1
    return {'ledger_sha256': ledger_sha, 'scope': 'mixed-version retrospective checks; no aggregate accuracy',
            'independent_count': 0, 'coverage': dict(Counter(item['status'] for item in items)),
            'coverage_by_prediction_origin': by_origin, 'coverage_by_target_kind': by_target_kind, 'items': items}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('database', type=Path)
    parser.add_argument('ledger', type=Path)
    parser.add_argument('archive_plan', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    report = review(args.database, args.ledger, args.archive_plan)
    with args.output.open('x', encoding='utf-8') as output:
        json.dump(report, output, ensure_ascii=False, indent=2)
        output.write('\n')
    print(json.dumps(report['coverage'], ensure_ascii=False))


if __name__ == '__main__':
    main()
