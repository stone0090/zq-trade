"""Build a read-only, dimension-level ZQ-Trade GT quality ledger."""
import argparse
from collections import Counter, defaultdict
from datetime import datetime
from functools import lru_cache
from hashlib import file_digest
import json
from math import isclose, isfinite
from pathlib import Path
import sqlite3
import sys
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from web.services.gt_context import digest


DIMENSIONS = ('DL', 'PT', 'LK', 'SF', 'TY', 'DN')
HIGH, AMBIGUOUS, WRONG, MISSING = '高可信', '有歧义', '确认有误', '证据不足'
PENDING = {None, '', '待定'}
ZONES = {'cn': 'Asia/Shanghai', 'hk': 'Asia/Hong_Kong', 'us': 'America/New_York'}


@lru_cache(maxsize=None)
def file_sha(path):
    path = Path(path)
    if not path.is_absolute() or not path.is_file():
        return None
    with path.open('rb') as stream:
        return file_digest(stream, 'sha256').hexdigest()


def check_ref(ref):
    path, declared = ref.get('path'), ref.get('sha256')
    observed = file_sha(path) if path else None
    return {**ref, 'status': ('missing' if observed is None else 'verified' if observed == declared else 'digest_mismatch')}


def source_observation_matches(observation, references, dataset, review, target, *, allow_cutoff=False):
    if (observation.get('period') != dataset.get('period') or observation.get('period') != review.get('period')
            or observation.get('direction') not in ('long', 'short')
            or observation['direction'] != review.get('direction')
            or not (review.get('direction_status') or '').startswith('confirmed')
            or not any(ref['role'] == 'teacher_commentary' for ref in references)):
        return False
    bars = dataset.get('bars', [])
    frame_shas = {r['sha256'] for r in references if r['role'] == 'teacher_observation_frame'}
    anchors = observation.get('anchors', [])
    times = [anchor['time'] for anchor in anchors]
    eligible_times = times if allow_cutoff else times[:-1]
    if (len(anchors) < 2 or times != sorted(set(times))
            or times[-1] != dataset.get('cutoff') or observation.get('at_or_before') not in eligible_times
            or len({anchor['frame_sha256'] for anchor in anchors}) != len(anchors)):
        return False
    by_time = {bar['time']: bar for bar in bars}
    members = target.get('bar_ids', [])
    span_limit = by_time.get(observation.get('at_or_before'))
    if (span_limit is None or not members or any(type(i) is not int for i in members)
            or members != sorted(set(members)) or not 0 <= members[0] <= members[-1] <= span_limit['id']):
        return False
    # Neighboring candles can establish the chart clock, but cannot certify a counted member's prices.
    anchored_ids = {by_time[time]['id'] for time in times if time in by_time}
    if not set(members).issubset(anchored_ids):
        return False
    launch_id = target.get('observed_launch_bar_id')
    if launch_id is not None and (type(launch_id) is not int or not members[-1] < launch_id <= span_limit['id']):
        return False
    columns = ('Open', 'High', 'Low', 'Close')
    for anchor in anchors:
        bar = by_time.get(anchor['time'])
        prices = anchor.get('ohlc', [])
        if (bar is None or anchor['frame_sha256'] not in frame_shas or len(prices) != 4
                or not all(type(price) in (int, float)
                           and isclose(price, bar[column], rel_tol=0, abs_tol=0.005)
                           for price, column in zip(prices, columns, strict=True))):
            return False
    return True


def historical_observation_receipt(observation, references, dataset, review, target, answer):
    """Bind a teacher's condition about one reviewed closed candle to a no-future prefix."""
    edge = next((bar for bar in dataset['bars'] if bar['time'] == observation.get('at_or_before')), None)
    if (edge is None or target.get('bar_ids') != [edge['id']]
            or target.get('observed_launch_bar_id') is not None
            or type(target.get('expected')) is not bool or answer.get('kind') != 'condition'):
        return None
    prefix = {**dataset, 'cutoff': edge['time'], 'bars': dataset['bars'][:edge['id'] + 1]}
    fingerprint = digest(prefix)
    if observation.get('prefix_sha256') != fingerprint or not source_observation_matches(
            observation, references, prefix, review, target, allow_cutoff=True):
        return None
    return {'input_sha256': fingerprint, 'cutoff': edge['time'], 'rows': len(prefix['bars']),
            'expected_start_bar_id': edge['id'], 'expected_end_bar_id': edge['id']}


def measured_window_receipt(window, references, dataset, review, target):
    if (window.get('period') != '1h' or dataset.get('period') != '1h' or review.get('period') != '1h'
            or window.get('direction') not in ('long', 'short') or window['direction'] != review.get('direction')
            or not (review.get('direction_status') or '').startswith('confirmed')
            or not any(ref['role'] == 'teacher_commentary' for ref in references)
            or not any(ref['role'] == 'teacher_range_ruler' and ref['sha256'] == window.get('frame_sha256')
                       for ref in references)):
        return None
    bars = dataset['bars']
    by_time = {bar['time']: bar['id'] for bar in bars}
    start, end = (by_time.get(window.get(key)) for key in ('start', 'end'))
    if start is None or end is None or end < start:
        return None
    measured = bars[start:end + 1]
    if any(not isinstance(bar.get('Volume'), (float, int)) or not (bar['Volume'] > 0)
           for bar in measured):
        return None
    if target.get('property') == 'index_distance_to_observation':
        count = window.get('displayed_bar_distance')
        anchors = window.get('endpoint_prices', [])
        frame_shas = {ref['sha256'] for ref in references if ref['role'] == 'teacher_endpoint_frame'}
        if (type(count) is not int or count <= 0 or count != end-start or count != target.get('expected')
                or target.get('bar_ids') != [start, end-1]
                or len(anchors) != 2 or len({a.get('frame_sha256') for a in anchors}) != 2):
            return None
        for anchor, bar in zip(anchors, (measured[0], measured[-1]), strict=True):
            prices = anchor.get('ohlc', [])
            if (anchor.get('time') != bar['time'] or anchor.get('frame_sha256') not in frame_shas
                    or len(prices) != 4 or not all(
                        type(v) in (int, float) and isclose(v, bar[column], rel_tol=0, abs_tol=0.005)
                        for v, column in zip(prices, ('Open','High','Low','Close'), strict=True))):
                return None
    else:
        count = window.get('count_including_endpoints')
        if type(count) is not int or count != len(measured) or count != target.get('expected'):
            return None
        if 'bar_ids' in target and target['bar_ids'] != [start, end]:
            return None
        observed = window.get('ruler_prices') or {}
        prices = {'first_open': measured[0]['Open'], 'last_close': measured[-1]['Close'],
                  'range_high': max(bar['High'] for bar in measured), 'range_low': min(bar['Low'] for bar in measured)}
        if 'displayed_start_price' in observed:
            if 'first_open' in observed or not window.get('separate_start_anchor'):
                return None
            observed = {**observed}
            observed['first_open'] = observed.pop('displayed_start_price')
        if set(observed) != prices.keys():
            return None
        for key, price in prices.items():
            seen = observed[key]
            if type(seen) not in (int, float):
                return None
            if isclose(seen, price, rel_tol=0, abs_tol=0.005):
                continue
            anchor = window.get('separate_start_anchor')
            if (key != 'first_open' or not anchor
                    or not matched_quote_anchor(anchor, measured[0], references)
                    or not any(isclose(seen, field, rel_tol=0, abs_tol=0.005) for field in anchor['ohlc'])):
                return None
    prefix = {**dataset, 'cutoff': window['end'], 'bars': bars[:end + 1]}
    return {'input_sha256': digest(prefix), 'cutoff': prefix['cutoff'], 'rows': len(prefix['bars']),
            'expected_start_bar_id': start, 'expected_end_bar_id': end}


def matched_quote_anchor(anchor, bar, references, *, check_open=True):
    prices = anchor.get('ohlc', [])
    if (anchor.get('time') != bar['time'] or len(prices) != 4 or not any(
            item['role'] == 'teacher_endpoint_frame' and item['sha256'] == anchor.get('frame_sha256')
            for item in references)):
        return False
    # A four-price tooltip is shown at cent precision; stored US four prices may have float32 rounding.
    return all(type(value) in (int, float)
               and (key == 'Open' and not check_open or
                    abs(value-bar[key]) <= 0.005 + abs(bar[key]) * 2**-24)
               for key, value in zip(('Open','High','Low','Close'), prices, strict=True))


def historical_ty_receipt(window, references, dataset, review, target, answer):
    count_only = target.get('scope') == 'teacher_counted_historical_window'
    if (window.get('period') != dataset.get('period') or dataset.get('period') != review.get('period')
            or dataset.get('period') != '1h'
            or window.get('direction') != review.get('direction') or review.get('direction') not in ('long','short')
            or not (review.get('direction_status') or '').startswith('confirmed')
            or not any(ref['role'] == 'teacher_commentary' for ref in references)
            or (answer.get('kind'), answer.get('value')) != (
                'count' if count_only else 'grade', target.get('expected'))):
        return None
    bars = dataset['bars']
    by_time = {bar['time']:bar for bar in bars}
    edge = by_time.get(window.get('cutoff'))
    spans = target.get('allowed_spans', [])
    excluded = target.get('excluded_bar_ids', [])
    anchors = window.get('anchors', [])
    if (edge is None or not spans or (not count_only and not excluded) or len(anchors) < 2
            or len({anchor.get('frame_sha256') for anchor in anchors}) != len(anchors)):
        return None
    if (count_only and (len(spans) != 1 or type(target['expected']) is not int
                        or spans[0][1]-spans[0][0]+1 != target['expected'])):
        return None
    witnessed = []
    for anchor in anchors:
        bar = by_time.get(anchor.get('time'))
        if not bar or bar['id'] > edge['id']:
            return None
        difference = anchor.get('documented_open_difference')
        if not matched_quote_anchor(anchor, bar, references, check_open=difference is None):
            return None
        if difference is not None and (
                not count_only or difference != bar['Open']
                or not isclose(abs(anchor['ohlc'][0] - difference), 0.01, rel_tol=0, abs_tol=1e-7)):
            return None
        witnessed.append(bar['id'])
    if witnessed != sorted(set(witnessed)) or witnessed[-1] != edge['id']:
        return None
    for first, last in spans:
        if not 0 <= first <= last <= edge['id'] or set(range(first,last+1)) - set(witnessed):
            return None
    if excluded and (not set(excluded) <= set(witnessed) or max(excluded) >= min(span[0] for span in spans)):
        return None
    prefix = {**dataset, 'cutoff':edge['time'], 'bars':bars[:edge['id']+1]}
    if window.get('prefix_sha256') != digest(prefix):
        return None
    return {'input_sha256':digest(prefix), 'cutoff':edge['time'], 'rows':len(prefix['bars']),
            'expected_start_bar_id':min(span[0] for span in spans), 'expected_end_bar_id':edge['id']}


def evaluation_input_binding(measured_window, matched_observation, observation_inputs, observation, whole_input):
    if measured_window:
        return {'binding': 'source_bound_historical_window', **measured_window}
    if matched_observation:
        _, dataset, _ = observation_inputs
        cutoff = observation['at_or_before']
        bars = [bar for bar in dataset['bars'] if bar['time'] <= cutoff]
        prefix = {**dataset, 'cutoff': cutoff, 'bars': bars}
        return {'binding': 'source_bound_observation', 'input_sha256': digest(prefix),
                'cutoff': cutoff, 'rows': len(bars)}
    return {'binding': 'same_teacher_decision', 'input_sha256': whole_input['sha256'],
            'cutoff': whole_input['cutoff'], 'rows': whole_input['rows']}


def evaluation_target_kind(target):
    """Determine what is being scored, independently of the stored letter grade."""
    if not isinstance(target, dict) or not isinstance(target.get('property'), str) or not target['property'].strip():
        raise ValueError('评分目标缺具体命题')
    value = target.get('expected')
    if type(value) is bool:
        return 'condition'
    if type(value) is int and value >= 0:
        return 'count'
    if isinstance(value, str) and value in ('S', 'A', 'B', 'C', '1st', '2nd', '3rd'):
        return 'grade'
    raise ValueError('评分目标缺有效评级、计数或局部条件')


def resolve_review(entry, label, review_sha, frozen, can_verify, observation_inputs=None):
    status = entry.get('status', HIGH)
    references = [check_ref(ref) for ref in entry.get('references', [])]
    if (status not in (HIGH, AMBIGUOUS, WRONG, MISSING) or entry['review_sha256'] != review_sha
            or entry['label_sha256'] != digest(label) or not entry.get('claim')
            or any(ref['status'] != 'verified' for ref in references)):
        raise ValueError(f'复核项证据改变，拒绝引用旧裁决 {entry["stock_id"]}/{entry["dimension"]}')
    declared = entry.get('frozen_sha256')
    if declared and not any(item['valid'] and item['sha256'] == declared for item in frozen):
        raise ValueError(f'复核所用冻结行情无法验证 {entry["stock_id"]}/{entry["dimension"]}')
    matched_observation = False
    measured_window = None
    observation = entry.get('source_observation')
    window = entry.get('source_measured_window')
    ty_window = entry.get('source_historical_ty_grade') or entry.get('source_historical_ty_count')
    if status == HIGH and observation_inputs:
        origin, dataset, review = observation_inputs
        target = entry.get('evaluation_target') or {}
        if origin and origin == declared and target.get('official_grade_eligible') is False and target.get('held_out') is False:
            if observation and target.get('scope') == 'source_bound_historical_observation':
                matched_observation = source_observation_matches(observation, references, dataset, review, target)
            elif observation and target.get('scope') == 'teacher_closed_candle_observation':
                measured_window = historical_observation_receipt(observation, references, dataset, review, target,
                                                                  entry.get('teacher_answer') or {})
            elif (window and entry['dimension'] == 'DL' and target.get('scope') == 'teacher_measured_historical_window'
                  and target.get('property') in ('inclusive_bar_count','index_distance_to_observation')):
                measured_window = measured_window_receipt(window, references, dataset, review, target)
            elif (ty_window and entry['dimension'] == 'TY'
                  and target.get('scope') in ('teacher_graded_historical_window','teacher_counted_historical_window')):
                measured_window = historical_ty_receipt(ty_window, references, dataset, review,
                                                        target, entry.get('teacher_answer') or {})
    whole_input = next((item for item in frozen if can_verify and item['same_teacher_input']
                        and item['sha256'] == declared), None)
    if status == HIGH and not (whole_input or matched_observation or measured_window):
        raise ValueError(f'高可信项缺同一时点、方向或来源证据 {entry["stock_id"]}/{entry["dimension"]}')
    answer = entry.get('teacher_answer')
    if status == HIGH:
        target = entry.get('evaluation_target')
        target_kind = evaluation_target_kind(target)
        if target_kind == 'grade' and (not answer or answer.get('kind') != 'grade'):
            raise ValueError(f'评分字母缺老师明确评级 {entry["stock_id"]}/{entry["dimension"]}')
        if answer and (target_kind != answer['kind']
                       or target_kind in ('grade', 'count') and target['expected'] != answer['value']):
            raise ValueError(f'评分目标和老师原判不一致 {entry["stock_id"]}/{entry["dimension"]}')
    if answer:
        kind, value = answer['kind'], answer['value']
        start, end = answer['video_seconds']
        intervals = [entry['teacher_video_interval_seconds'],
                     *entry.get('additional_teacher_video_intervals_seconds', [])]
        answer_references = references
        if 'source_reference' in answer:
            ref = check_ref(answer['source_reference'])
            if ref['status'] != 'verified':
                raise ValueError(f'老师原判的补充证据未能验证 {entry["stock_id"]}/{entry["dimension"]}')
            answer_references = [*references, ref]
        grades = ('1st', '2nd', '3rd') if entry['dimension'] == 'SF' else ('S', 'A', 'B', 'C')
        valid_value = (
            (kind == 'grade' and value in grades)
            or (kind == 'count' and type(value) is int and value >= 0)
            or (kind == 'condition' and isinstance(value, str) and bool(value.strip()))
        )
        if (status == WRONG or not valid_value or not answer['scope'].strip()
                or not any(left <= start < end <= right for left, right in intervals)
                or not any(ref['role'] in ('teacher_asr', 'teacher_commentary') for ref in answer_references)):
            raise ValueError(f'老师原判缺有效口述证据或超出复核区间 {entry["stock_id"]}/{entry["dimension"]}')
    locked_input = (evaluation_input_binding(measured_window, matched_observation, observation_inputs,
                                             observation, whole_input) if status == HIGH else None)
    return {**entry, 'status': status, 'references': references, 'evaluation_input': locked_input,
            'matched_source_observation': matched_observation, 'measured_window_input': measured_window}


def valid_bar_prices(bar):
    opened, high, low, closed = (bar.get(key) for key in ('Open', 'High', 'Low', 'Close'))
    prices = (opened, high, low, closed)
    return (all(type(price) in (int, float) and isfinite(price) for price in prices)
            and low <= min(opened, closed) <= max(opened, closed) <= high)


def frozen_check(stock, review, saved, *, context_evidence_verified):
    card = json.loads(stock['score_card_json'] or '{}')
    original = card.get('input_evidence') or {}
    result = []
    for name, evidence in [('original', original), ('prepared', saved)]:
        dataset = evidence.get('dataset') or {}
        bars = dataset.get('bars') or []
        time_convention = dataset.get('bar_time_convention')
        if not bars:
            issues = ['missing_bars']
        elif not isinstance(bars, list) or not all(isinstance(bar, dict) for bar in bars):
            issues = ['invalid_bar_shape']
        else:
            times = [bar.get('time') for bar in bars]
            checks = (
                ('fingerprint_mismatch', digest(dataset) == evidence.get('sha256')),
                ('instrument_mismatch', (dataset.get('symbol'), dataset.get('market')) == (stock['symbol'], stock['market'])),
                ('timezone_mismatch', dataset.get('timezone') == ZONES.get(stock['market'])),
                ('bar_end_not_verified', time_convention == 'exchange_local_bar_end'),
                ('bar_id_sequence_invalid', [bar.get('id') for bar in bars] == list(range(len(bars)))),
                ('invalid_ohlc', all(valid_bar_prices(bar) for bar in bars)),
                ('bar_time_order_invalid', all(isinstance(time, str) and time for time in times)
                 and all(a < b for a, b in zip(times, times[1:]))),
                ('cutoff_not_final_bar', dataset.get('cutoff') == times[-1]),
            )
            issues = [reason for reason, passed in checks if not passed]
        valid = not issues
        teacher_cutoff = review.get('teacher_decision_time')
        local = None
        if teacher_cutoff and stock['market'] in ZONES:
            when = datetime.fromisoformat(teacher_cutoff)
            if when.tzinfo is not None:
                local = when.astimezone(ZoneInfo(ZONES[stock['market']])).strftime('%F %T')
        teacher_clock_bound = bool(valid and local and dataset['cutoff'] == local
                                   and dataset.get('period') == review.get('period')
                                   and review.get('input_sha256') == evidence.get('sha256'))
        result.append({'kind': name, 'valid': valid, 'present': bool(dataset),
                       'sha256': evidence.get('sha256'), 'cutoff': dataset.get('cutoff'),
                       'rows': len(bars) if isinstance(bars, list) else 0,
                       'bar_time_convention': time_convention, 'integrity_issues': issues,
                       'teacher_clock_bound': teacher_clock_bound,
                       'same_teacher_input': teacher_clock_bound and context_evidence_verified})
    return result


def source_check(material):
    entry = json.loads(material['materials_json'])['case']
    package = Path(material['source_root']) / material['package_id'] / 'package.json'
    refs = [check_ref({'role': 'package', 'path': str(package), 'sha256': material['source_package_sha256']})]
    frame = entry.get('original_frame') or {}
    if frame:
        refs.append(check_ref({'role': 'package_original_frame', 'path': frame.get('path'), 'sha256': frame.get('sha256')}))
    spans = entry.get('judgment_ASR_context') or entry.get('actual_ASR_context') or []
    return {'package_id': material['package_id'], 'case_id': material['case_id'],
            'refs': refs, 'teacher_source_time_seconds': entry.get('judgment_seconds'),
            'teacher_source_summary': entry.get('teacher_conclusion_from_existing_ASR'),
            'transcript_extract_present': bool(spans), 'source_label_origin': entry.get('ASR_quotation_status'),
            'identity': entry.get('symbol'), 'period': entry.get('period')}


def grouped(conn, sql):
    rows = defaultdict(list)
    for row in conn.execute(sql):
        rows[row['stock_id']].append(dict(row))
    return rows


def audit(db, verdicts):
    with sqlite3.connect(db.resolve().as_uri() + '?mode=ro', uri=True) as conn:
        conn.row_factory = sqlite3.Row
        conn.execute('PRAGMA query_only=ON')
        conn.execute('BEGIN')
        stocks = [dict(row) for row in conn.execute('SELECT * FROM stocks WHERE is_gt_sample=1 ORDER BY market,symbol,id')]
        labels = grouped(conn, 'SELECT * FROM labels ORDER BY created_at,id')
        contexts = grouped(conn, 'SELECT * FROM gt_context_reviews')
        sources = grouped(conn, 'SELECT * FROM gt_teacher_materials ORDER BY package_id,case_id')
        prepared = grouped(conn, 'SELECT * FROM gt_analysis_inputs')

    result, used = [], set()
    for stock in stocks:
        sid = stock['id']
        matches = contexts[sid]
        review = json.loads(matches[0]['review_json']) if len(matches) == 1 else {}
        context_ok = bool(review and digest(review) == matches[0]['review_sha256']
                          and (review['stock_id'], review['symbol'], review['market']) == (sid, stock['symbol'], stock['market']))
        saved = json.loads(prepared[sid][0]['evidence_json']) if prepared[sid] else {}
        material = [source_check(row) for row in sources[sid]]
        refs = [check_ref(ref) for ref in review.get('decision_evidence', [])]
        if review.get('source_audit'):
            refs.append(check_ref(review['source_audit']))
        roles = {ref['role'] for ref in refs if ref['status'] == 'verified'}
        package_frame_ok = any(ref['role'] == 'package_original_frame' and ref['status'] == 'verified'
                               for item in material for ref in item['refs'])
        package_ok = bool(material and all(ref['status'] == 'verified' for item in material
                                           for ref in item['refs'] if ref['role'] == 'package'))
        source_keys = ('package_id', 'case_id', 'source_package_sha256')
        bound_sources = {tuple(binding.get(key) for key in source_keys) for binding in review.get('source_bindings', [])}
        actual_sources = {tuple(row[key] for key in source_keys) for row in sources[sid]}
        source_binding_ok = bool(actual_sources and actual_sources == bound_sources)
        identity_error = review.get('review_status') == 'source_identity_misattribution'
        origin = review.get('origin')
        label = labels[sid][0] if len(labels[sid]) == 1 else {}
        can_verify = (context_ok and package_ok and source_binding_ok and {'teacher_context', 'decision_frame'} <= roles
                      and review.get('direction_status') == 'confirmed'
                      and review.get('source_price_basis_status') not in ('mismatch', 'unconfirmed'))
        frozen = frozen_check(stock, review, saved, context_evidence_verified=can_verify)
        dims = {}
        for name in DIMENSIONS:
            grade, note = (label.get(name.lower() + suffix) for suffix in ('_grade', '_note'))
            prior = (review.get('independent_dimension_review') or {}).get(name)
            reason, status = '原证据或该维裁决不足。', MISSING
            accepted = verdicts.get((sid, name))
            resolved = None
            if identity_error:
                reason, status = '来源复核确认引用了其他品种，历史来源归属有误。', WRONG
                if accepted and context_ok and label:
                    resolved = resolve_review(accepted, label, matches[0]['review_sha256'], frozen, False)
                    if resolved['status'] != WRONG:
                        raise ValueError(f'来源错绑仍未更正 {sid}/{name}')
                    reason = resolved['claim']
                    used.add((sid, name))
            elif not context_ok or not label:
                reason = '样本身份、复核指纹或标签版本未能绑定。'
            elif origin == 'user_reference':
                reason = '用户参考标注，尚未关联老师原图和具体裁决。'
            elif accepted:
                observation_inputs = None
                measured = accepted.get('source_measured_window') or {}
                source_scope = (accepted.get('source_observation') or measured
                                or accepted.get('source_historical_ty_grade') or accepted.get('source_historical_ty_count'))
                if (source_scope and package_ok and source_binding_ok and (
                        review.get('source_price_basis_status') not in ('mismatch', 'unconfirmed')
                        or (source_scope is measured and measured.get('separate_start_anchor')))):
                    original = json.loads(stock['score_card_json'] or '{}').get('input_evidence') or {}
                    observation_inputs = (original.get('sha256'), original.get('dataset') or {}, review)
                resolved = resolve_review(accepted, label, matches[0]['review_sha256'], frozen,
                                          can_verify, observation_inputs)
                reason, status = resolved['claim'], resolved['status']
                used.add((sid, name))
            elif review.get('source_price_basis_status') == 'mismatch':
                reason, status = '老师图上的报价与冻结行情口径不相同。', AMBIGUOUS
            elif grade not in PENDING and isinstance(prior, list) and prior[0] != grade:
                reason, status = '现有标签与当前来源复核建议不同，需逐条裁决。', AMBIGUOUS
            elif grade not in PENDING and package_ok and (package_frame_ok or 'decision_frame' in roles):
                reason, status = '已有图与具体标签，需核实老师是否确认本维、对应结构与原截止。', AMBIGUOUS
            dims[name] = {'status': status, 'reason': reason, 'existing_grade': grade, 'existing_note': note,
                          'prior_dimension_review': prior, 'source_review': resolved,
                          'teacher_answer': (resolved or {}).get('teacher_answer'),
                          'verified_claim': resolved if status == HIGH else None}
        groups = Counter(d['status'] for d in dims.values())
        primary = next(level for level in (WRONG, HIGH, AMBIGUOUS, MISSING) if groups[level])
        result.append({'stock_id': sid, 'symbol': stock['symbol'], 'market': stock['market'], 'origin': origin,
                       'group': primary, 'dimensions': dims, 'independent_teacher_candidate': review.get('blind_test_ready') is True,
                       'review_sha256': matches[0]['review_sha256'] if matches else None, 'context_integrity': context_ok,
                       'source_binding_integrity': source_binding_ok,
                       'label_id': label.get('id'), 'label_sha256': digest(label) if label else None,
                       'teacher_direction': review.get('direction'), 'teacher_direction_status': review.get('direction_status'),
                       'teacher_cutoff': review.get('teacher_decision_time'), 'teacher_cutoff_status': review.get('time_status'),
                       'scope': review.get('case_scope'), 'freeze': frozen, 'source': material, 'references': refs})
    if used != set(verdicts):
        raise ValueError('复核清单中含不属于本次快照的条目，或身份仍有冲突')
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('db', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--reviewed', '--verified', dest='reviews', type=Path, action='append', default=[],
                        help='File with manually reviewed dimensions. Repeat to combine files.')
    parser.add_argument('--teacher-answers', type=Path,
                        help='Explicit teacher answers keyed to dimensions already reviewed from source.')
    parser.add_argument('--page-summary', type=Path,
                        help='Publish dimension-level review scope for the GT detail page.')
    args = parser.parse_args()
    inputs = (args.db, *args.reviews, args.teacher_answers)
    if args.output.resolve() in {path.resolve() for path in inputs if path is not None}:
        parser.error('The ledger output must differ from the database and review inputs')
    entries = [entry for path in args.reviews for entry in json.loads(path.read_text())]
    verdicts = {(x['stock_id'], x['dimension']): x for x in entries}
    if len(verdicts) != len(entries):
        raise ValueError('重复的已复核维度')
    if args.teacher_answers:
        for item in json.loads(args.teacher_answers.read_text()):
            key = (item['stock_id'], item['dimension'])
            if key not in verdicts or 'teacher_answer' in verdicts[key]:
                raise ValueError(f'老师原判没有唯一的来源复核记录 {key}')
            verdicts[key]['teacher_answer'] = item['teacher_answer']
    result = audit(args.db, verdicts)
    teacher_rows = [row for row in result if row['origin'] == 'weekly_teacher']
    exact_rows = [row for row in teacher_rows if any(item['same_teacher_input'] for item in row['freeze'])]
    answers = [{'stock_id': row['stock_id'], 'symbol': row['symbol'], 'dimension': name,
                'same_input_review_status': dimension['status'], **dimension['teacher_answer']}
               for row in teacher_rows for name, dimension in row['dimensions'].items()
               if dimension['teacher_answer'] is not None]
    report = {'checked_at': datetime.now(tz=ZoneInfo('Asia/Shanghai')).isoformat(timespec='seconds'),
              'scope': '老师明确给出的评级、计数或条件按原意记录。dimensions.status 单独记录本地同输入可复验情况。',
              'cases': len(result), 'by_origin': dict(Counter(x['origin'] for x in result)),
              'recorded_teacher_answers': len(answers),
              'recorded_teacher_answers_by_kind': dict(Counter(item['kind'] for item in answers)),
              'case_groups': dict(Counter(x['group'] for x in result)),
              'dimension_groups': dict(Counter(d['status'] for x in result for d in x['dimensions'].values())),
              'source_reviewed_dimensions': sum(d['source_review'] is not None for x in result for d in x['dimensions'].values()),
              'source_reviewed_cases': sum(any(d['source_review'] is not None for d in x['dimensions'].values()) for x in result),
              'dimension_groups_by_name': {name: dict(Counter(x['dimensions'][name]['status'] for x in result)) for name in DIMENSIONS},
              'teacher_clock_bound_any': sum(any(item['teacher_clock_bound'] for item in row['freeze'])
                                             for row in teacher_rows),
              'teacher_input_exact_any': len(exact_rows),
              'teacher_direction_counts': dict(Counter(row['teacher_direction'] or 'unknown' for row in teacher_rows)),
              'same_input_teacher_direction_counts': dict(Counter(row['teacher_direction'] or 'unknown' for row in exact_rows)),
              'matched_source_observations': sum(bool((d['verified_claim'] or {}).get('matched_source_observation'))
                                                 for row in result for d in row['dimensions'].values()),
              'matched_teacher_windows': sum(bool((d['verified_claim'] or {}).get('measured_window_input'))
                                              for row in result for d in row['dimensions'].values()),
              'formal_blind_ready': sum(x['independent_teacher_candidate'] for x in result),
              'teacher_answers': answers, 'rows': result}
    with args.output.open('x', encoding='utf-8') as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
        stream.write('\n')
    if args.page_summary:
        summary = {}
        for row in teacher_rows:
            if row['group'] != HIGH:
                continue
            summary[row['stock_id']] = {
                'label_sha256': row['label_sha256'],
                'review_sha256': row['review_sha256'],
                'original_input_sha256': row['freeze'][0]['sha256'],
                'dimensions': {name: {'status': detail['status'], 'reason': detail['reason'],
                                      'teacher_answer': detail['teacher_answer'],
                                      'scope': (detail['verified_claim'] or {}).get('evaluation_target', {}).get('property')}
                               for name, detail in row['dimensions'].items()},
            }
        with args.page_summary.open('x', encoding='utf-8') as stream:
            json.dump(summary, stream, ensure_ascii=False, indent=2)
            stream.write('\n')
    print(json.dumps({k: v for k, v in report.items() if k not in ('rows', 'teacher_answers')},
                     ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
