"""Check standard GT qualification against the selected structure and launch."""

from contextlib import ExitStack, contextmanager
from dataclasses import replace
from statistics import median
from unittest.mock import patch

PASSING = {'S', 'A', 'B'}
ENTRY = ('bar', 'direction', 'entry_sha')


def completed_platform_rounds(bars, start, launch, band, direction):
    """Use one price band and require a retreat before closing each round."""
    window = bars[start:launch]
    if not window:
        return []
    unit = median(bar['High'] - bar['Low'] for bar in window)
    if unit <= 0:
        return []

    sign = 1 if direction == 'long' else -1
    near, far = sorted(sign * value for value in band)
    low_key, high_key = ('Low', 'High') if sign > 0 else ('High', 'Low')
    first = last = None
    rounds = []
    for i, bar in enumerate(window, start):
        low, high = sign * bar[low_key], sign * bar[high_key]
        if low <= far and high >= near:
            first = i if first is None else first
            last = i
        elif first is not None and sign * bar['Close'] <= near - unit:
            rounds.append((first, last, i))
            first = last = None
    return rounds


def recovered_waiting_platform(bars, start, stop, at, band, direction, market):
    """Check a short PT seed against its recovered consolidation before a departure."""
    import pandas as pd
    from core.analyzer.platform import analyze_platform
    from core.analyzer.structure import measure_explicit_structure
    from core.analyzer.structure_cycles import recover_price_cycles
    from core.teacher_v3_momentum import active_phase, contact_roles
    from core.teacher_v3_platform import group_retests
    from core.teacher_v3_release import confirmation_clock
    from core.types import AnalyzerConfig

    if not 0 <= start < stop <= at < len(bars) or not 10 <= stop - start < 90:
        return None

    def waiting(level):
        observed = confirmation_clock(bars, level, [stop, at], direction)['bars'][-1]
        return observed['phase'] == 'inside' and observed['range_contact']

    if not waiting(band):
        return None
    frame = pd.DataFrame(bars[:stop])
    frame.index = pd.DatetimeIndex(frame['time'])
    config = AnalyzerConfig()
    seed = measure_explicit_structure(frame, start, stop - 1, config)
    recovered = recover_price_cycles(frame, seed, market=market, direction=direction, config=config)
    start = recovered.structure_start_idx
    if stop - start < 90:
        return None

    side = 'resistance' if direction == 'long' else 'support'
    platform = analyze_platform(frame, recovered, config, market=market,
                                entry_direction='bullish' if side == 'resistance' else 'bearish',
                                boundary_search=True)
    alternative = tuple(getattr(platform, f'{side}_zone_{edge}') for edge in ('low', 'high'))
    if (not 0 < alternative[0] <= alternative[1]
            or max(band[0], alternative[0]) > min(band[1], alternative[1])
            or not waiting(alternative)):
        return None

    def episodes(level):
        timeline = contact_roles(bars, level, start, stop - 1, direction)
        reset, visits = active_phase(timeline)
        if reset is not None or not visits:
            return None
        groups, _ = group_retests(bars, [visit['span'] for visit in visits], stop - 1, direction)
        if groups is None or len(groups) != 2:
            return None
        by_start = {visit['span'][0]: visit['next_bar'] for visit in visits}
        return [(group[0][0], group[-1][1], by_start[group[-1][0]]) for group in groups]

    rounds = episodes(band)
    if rounds is None or rounds != episodes(alternative):
        return None
    return {'span': [start, stop - 1], 'band': list(band), 'comparison_band': list(alternative),
            'rounds': rounds}


def settled_platform_traversal(event):
    """A contact continuing toward the launch has not completed a traversal."""
    from core.teacher_v3_momentum import BREAKS

    return (bool(event and event.get('body_reaches_far_side'))
            and event['role'] in BREAKS and event['next_bar'] is not None
            and (event['role'] != 'crossed_and_returned' or bool(event['origin_side_closed_beyond'])))


def unconfirmed_platform_recovery(bars, start, stop, at, band, direction, market, selected_band):
    """Require independent retests after a platform has been traversed."""
    import pandas as pd
    from core.analyzer.platform import analyze_platform
    from core.analyzer.structure import measure_explicit_structure
    from core.gt_platform_evidence import band_candidates
    from core.teacher_v3_momentum import active_phase, contact_roles
    from core.teacher_v3_platform import group_retests
    from core.teacher_v3_release import confirmation_clock

    def history(level):
        clock = confirmation_clock(bars, level, [stop, at], direction)
        if clock['bars'][-1]['phase'] != 'first_outside_close':
            return None
        reset, visits = active_phase(contact_roles(bars, level, start, stop - 1, direction))
        if not settled_platform_traversal(reset):
            return None
        return reset['span'], visits

    def proof(level, observed):
        reset, visits = observed
        spans = [visit['span'] for visit in visits]
        groups, _ = group_retests(bars, spans, stop - 1, direction) if spans else ([], [])
        if groups is None or len(groups) >= 2:
            return None
        departure = {visit['span'][0]: visit['next_bar'] for visit in visits}
        rounds = [[group[0][0], group[-1][1], departure[group[-1][0]]] for group in groups]
        return {'band': list(level), 'reset': reset, 'rounds': rounds, 'contacts': spans}

    observed = history(band)
    original = proof(band, observed) if observed is not None else None
    if original is None:
        return None
    frame = pd.DataFrame(bars[:stop])
    frame.index = pd.DatetimeIndex(frame['time'])
    parent = measure_explicit_structure(frame, start, stop - 1)
    role = 'resistance' if direction == 'long' else 'support'
    platform = analyze_platform(frame, parent, market=market,
                                entry_direction='bullish' if direction == 'long' else 'bearish',
                                boundary_search=True)
    comparison = tuple(getattr(platform, f'{role}_zone_{edge}') for edge in ('low', 'high'))

    def comparable(level):
        if (level == tuple(band) or not 0 < level[0] <= level[1]
                or max(band[0], level[0]) > min(band[1], level[1])):
            return None
        occurrence = history(level)
        if (occurrence is not None
                and max(original['reset'][0], occurrence[0][0]) <= min(original['reset'][1], occurrence[0][1])):
            return occurrence
        return None

    primary = comparable(comparison)
    if primary is not None:
        chosen = proof(comparison, primary)
    else:
        # A disjoint winning band can hide a nearby candidate witnessing the
        # same traversal. Any compatible but unproven recovery protects the grade.
        alternatives = {}
        for level, source in band_candidates(bars, start, stop - 1, direction, market):
            if source['source'] != 'boundary_search' or level in alternatives:
                continue
            occurrence = comparable(level)
            if occurrence is None:
                continue
            measured = proof(level, occurrence)
            if measured is None:
                return None
            alternatives[level] = measured
        if not alternatives:
            return None
        comparison = min(alternatives, key=lambda level: (abs(sum(level) - sum(band)), level))
        chosen = alternatives[comparison]
        if chosen['rounds'] != original['rounds']:
            return None
    if chosen is None:
        return None
    if selected_band and tuple(selected_band) not in (tuple(band), comparison):
        selection = history(selected_band)
        if selection is None or proof(selected_band, selection) is None:
            return None
    return {'evaluated': original, 'comparison': chosen}


def contacts_start_in_adjustment(bars, band, start, first, launch, side):
    """Only separate adjustment touches that begin inside that adjustment."""
    from core.teacher_v3_momentum import contact_evidence

    episodes = contact_evidence(bars, band, start, launch - 1, side).values()
    spans = [episode['span'] for episode in episodes]
    return (any(first <= left for left, _ in spans)
            and not any(left < first <= right for left, right in spans))


def recovery_before_adjustment(bars, start, stop, at, band, side, market, alternative, tail):
    """Recheck a traversed platform before the adjustment attached to this launch."""
    span = tail.get('span')
    launch = tail.get('launch')
    if (not span or launch != stop or not start + 90 <= span[0] <= span[1] < launch <= at
            or span[1] - span[0] + 1 < 4):
        return None
    first = span[0]
    if not contacts_start_in_adjustment(bars, band, start, first, launch, side):
        return None
    measured = unconfirmed_platform_recovery(bars, start, first, at, band, side, market, alternative)
    if measured is None:
        return None
    return {**measured, 'adjustment': list(span), 'launch': launch}


def fallback_trials_before_launch(market, result, worker, retained_platform, spans):
    """Check retests when all balance readers agree but no price object was bound."""
    from core.gt_platform_evidence import band_candidates, group_retests
    from core.teacher_v3_momentum import active_phase, contact_roles
    from core.teacher_v3_release import confirmation_clock
    from core.types import AnalyzerConfig

    prediction = result['prediction']
    at, side = prediction['bar'], prediction['direction']
    launch = result['ty_observation']['launch']
    envelope = spans.get('balance_envelope_96')
    minimum = AnalyzerConfig().dl_min_klines
    if (retained_platform is None or prediction['grades']['pt'] != 'B' or not envelope
            or any(spans.get(f'balance_envelope_{width}') != envelope for width in (32, 64))
            or launch is None or not envelope[0] + minimum + 1 <= launch <= envelope[1] < at):
        return None

    bars = market['bars']
    start, end = envelope[0], launch - 1
    engine = worker.ty.engine

    def departs(level):
        clock = confirmation_clock(bars, level, [launch, at], side)['bars']
        first = next((row for row in clock if row['phase'] == 'first_outside_close'), None)
        return first is not None and clock[-1]['known_departure_bar'] == first['id']

    def rounds(left, level):
        reset, visits = active_phase(contact_roles(bars, level, left, end, side))
        if reset and not settled_platform_traversal(reset):
            return None
        groups, _ = group_retests(bars, [row['span'] for row in visits], end, side, band=level)
        if groups is None:
            return None
        return {'band': list(level), 'groups': groups, 'required': 2 if reset else 3}

    controls = []
    # Keeping and excluding the first transition bar must recover the same trials.
    for left in (start, start + 1):
        with use_recovered_parent(engine, prediction, [left, end]):
            mark = retained_platform(worker, market, prediction)
        if not mark or list(mark[:2]) != [left, end] or not departs(mark[2:]):
            return None
        measured = rounds(left, mark[2:])
        if not measured or measured['required'] != 3 or len(measured['groups']) != 2:
            return None
        controls.append(measured)
    if controls[0]['groups'] != controls[1]['groups']:
        return None

    alternatives = []
    for level, source in band_candidates(bars, start, end, side, market['market']):
        if source['source'] != 'boundary_search' or not departs(level):
            continue
        outcome = rounds(start, level)
        if outcome is None or len(outcome['groups']) >= outcome['required']:
            return None
        alternatives.append(outcome)
    if not alternatives:
        return None
    return {'span': [start, end], 'launch': launch, 'controls': controls, 'alternatives': alternatives}


@contextmanager
def use_recovered_parent(engine, prediction, parent):
    """Give existing DL, PT and LK readers the same parent at this exact entry."""
    if parent is None:
        yield
        return
    from core import teacher_v3_runtime
    from scripts.v3_benchmark.modular_v5 import pt_market_input, research_runtime_v3

    start, end = parent

    def bind(select, paired):
        def choose(snapshot, side, *args, **kwargs):
            result = select(snapshot, side, *args, **kwargs)
            if side != prediction['direction'] or snapshot['sha256'] != prediction['entry_sha']:
                return result
            structure, evidence = result if paired else (result, None)
            rear = structure.get('rear')
            if rear and not start < rear[0] <= rear[1] <= end:
                rear = None
            structure = {**structure, 'main': [start, end], 'rear': rear}
            return (structure, {**evidence, 'chosen': [start, end]}) if paired else structure
        return choose

    readers = ((teacher_v3_runtime, 'select_structure', False),
               (research_runtime_v3, 'select', True), (pt_market_input, 'extend_parent', True))
    namespace = type(engine).observations.__globals__
    with ExitStack() as scope:
        for owner, name, paired in readers:
            scope.enter_context(patch.object(owner, name, bind(getattr(owner, name), paired)))
        scope.enter_context(patch.dict(namespace, {'extend_parent': bind(namespace['extend_parent'], True)}))
        yield


def confirmed_rounds(bars, start, end, band, side):
    from core.teacher_v3_momentum import active_phase, contact_roles
    from core.teacher_v3_platform import group_retests

    reset, visits = active_phase(contact_roles(bars, band, start, end, side))
    if reset or not visits:
        return []
    groups, _ = group_retests(bars, [visit['span'] for visit in visits], end, side)
    return groups or []


@contextmanager
def use_selected_band(engine, worker, prediction, proof):
    """Read one alternative in the exact-entry contour, release and tail workers."""
    from scripts.v3_benchmark.modular_v5.pt_market_input import PTMarketInput

    original_observations = engine.observations
    original_contour = engine.contours.assess
    original_price = PTMarketInput.produce
    span, band, center = proof['span'], proof['band'], proof['center']

    def matches(context):
        return (context.side == prediction['direction'] and context.at == prediction['bar']
                and worker.deps.digest(context.dataset) == prediction['entry_sha'])

    def observations(*args, **kwargs):
        context, spans, counts, price = original_observations(*args, **kwargs)
        if matches(context):
            if list(spans['selected_structure']) != span:
                raise ValueError('平台重选与评估所用的整理段不一致')
            price = replace(price, facts={**price.facts, 'selected_center': center, 'selected_band': band})
        return context, spans, counts, price

    def price(reader, context, *args, **kwargs):
        original = original_price(reader, context, *args, **kwargs)
        if matches(context):
            return replace(original, facts={**original.facts, 'selected_center': center})
        return original

    def contour(context, observation):
        with patch.object(PTMarketInput, 'produce', price):
            return original_contour(context, observation)

    with (use_recovered_parent(engine, prediction, span),
          patch.object(engine, 'observations', observations),
          patch.object(engine.contours, 'assess', contour)):
        yield


def rescore_waiting_platform(market, result, worker, retained_platform):
    from core.gt_platform_evidence import waiting_platform_replacement
    from scripts.v3_benchmark.modular_v5.facts import plain

    prediction = result['prediction']
    grades = prediction['grades']
    if (grades['dl'] != 'S' or grades['pt'] != 'A' or grades['lk'] not in PASSING
            or grades['ty'] in PASSING or grades['dn'] != '不适用' or not retained_platform):
        return result
    original_basis = result.get('basis') or {}
    mark = original_basis.get('pt_mark') or retained_platform(worker, market, prediction)
    if mark is None:
        return result
    at, side = prediction['bar'], prediction['direction']
    proof = waiting_platform_replacement(market['bars'], at, side, market['market'], mark)
    if proof is None:
        return result

    ty = worker.ty
    try:
        with use_selected_band(ty.engine, worker, prediction, proof):
            menu = ty.engine.menu(market)
            measured = worker.deps.at(ty.bank, market, menu, (at, side))
            if any(measured[key] != prediction[key] for key in ENTRY) or measured['grades']['dl'] != 'S':
                return result
            # This evidence establishes three independent trials. The previous A
            # belonged to another band and does not establish A on the new band.
            trial = worker.deps.with_reference_letters(
                ty.bank, market, menu, prediction, {'pt': 'B', 'lk': measured['grades']['lk']})
            if not trial['effective'] or trial['result']['grades']['pt'] != 'B':
                return result
            rerated = plain(worker.rate(market, ty.sf.rate(market, trial['result'])))
    except AssertionError as error:
        if ty.editor.__globals__['unsupported_control'](error):
            return result
        raise
    revised = rerated['prediction']
    if (any(revised[key] != prediction[key] for key in ENTRY)
            or revised['grades']['dl'] != 'S' or revised['grades']['lk'] not in PASSING
            or revised['grades']['ty'] in PASSING or revised['grades']['dn'] != '不适用'
            or rerated['ty_observation']['launch'] != result['ty_observation']['launch']):
        return result
    return {**result, **rerated, 'reselected_platform': plain(proof),
            'basis': {**original_basis, **(rerated.get('basis') or {}),
                      'pt_mark': [*proof['span'], *proof['band']],
                      'changed_dimensions': [dim for dim in grades if grades[dim] != revised['grades'][dim]]}}


def balance_after_deep_return(bars, span, band, side):
    """Return a measured proposal only when three clean tests belong to the later balance."""
    from collections import defaultdict

    from core.analyzer.structure_cycles import SCALES, confirmed_swings
    from core.types import AnalyzerConfig

    start, end = span
    retests = confirmed_rounds(bars, start, end, band, side)
    if len(retests) < 5:
        return None
    from pandas import DataFrame

    frame = DataFrame(bars[:end+1])
    sign = 1 if side == 'long' else -1
    origin_role = 'low' if side == 'long' else 'high'
    far = 'High' if side == 'long' else 'Low'
    closes = [sign*bar['Close'] for bar in bars[:end+1]]
    for split in range(2, len(retests) - 2):
        older_end = retests[split-1][-1][1]
        newer_first = retests[split][0][0]
        recovery = defaultdict(list)
        for scale in SCALES:
            pivots, noise = confirmed_swings(frame, scale)
            for index, kind, known in pivots:
                if kind != origin_role or not older_end < index < known < newer_first:
                    continue
                prior = [left for left, role, _ in pivots
                         if retests[0][0][0] < left < older_end and role == origin_role]
                later = [left for left, role, confirmed in pivots
                         if newer_first < left < retests[-1][0][0] and confirmed <= end and role == origin_role]
                if not prior or len(later) < 2:
                    continue
                earlier_floor = min(closes[left] for left in prior)
                leave = [i for i in range(older_end+1, known) if sign*bars[i][far] < earlier_floor]
                if not any(a+1 == b for a, b in zip(leave, leave[1:])):
                    continue
                if min(closes[left] for left in later) <= closes[index] + float(noise[index]):
                    continue
                if min(closes[known:end+1]) <= closes[index]:
                    continue
                recovery[index].append({'scale': scale, 'confirmed_at': known, 'earlier_floor': sign*earlier_floor,
                                        'outside_earlier_floor': leave, 'later_return_pivots': later,
                                        'local_atr': float(noise[index])})
        supported = {pivot: proof for pivot, proof in recovery.items() if len(proof) >= 2}
        if len(supported) != 1:
            continue
        pivot, proof = next(iter(supported.items()))
        begin = min(row['confirmed_at'] for row in proof)
        if end-begin+1 < AnalyzerConfig().dl_min_klines:
            continue
        later = confirmed_rounds(bars, begin, end, band, side)
        if later != retests[split:]:
            continue
        return {'original': [start, end], 'proposed': [begin, end], 'price_band': list(band),
                'reset_pivot': pivot, 'older_rounds': retests[:split], 'newer_rounds': later,
                'scale_proofs': proof}
    return None


def rescore_reentered_parent(market, result, worker, retained_platform):
    from scripts.v3_benchmark.modular_v5.facts import plain

    prediction = result['prediction']
    grades = prediction['grades']
    if (grades['dl'] != 'S' or grades['pt'] not in PASSING or grades['lk'] not in PASSING
            or retained_platform is None):
        return result
    mark = (result.get('basis') or {}).get('pt_mark')
    if mark is None:
        mark = retained_platform(worker, market, prediction)
    at, side = prediction['bar'], prediction['direction']
    if not mark or not 0 <= mark[0] < mark[1] < at:
        return result
    proof = balance_after_deep_return(market['bars'], mark[:2], mark[2:], side)
    if proof is None:
        return result

    ty = worker.ty
    with use_recovered_parent(ty.engine, prediction, proof['proposed']):
        context, spans, _, _ = ty.engine.observations(market, at, side)
        if (worker.deps.digest(context.dataset) != prediction['entry_sha']
                or list(spans.get('selected_structure') or ()) != proof['proposed']):
            return result
        native = worker.deps.at(ty.bank, market, ty.engine.menu(market), (at, side))
        if (any(native[key] != prediction[key] for key in ENTRY)
                or any(native['grades'][key] != grades[key] for key in ('dl', 'pt'))):
            return result
        rerated = plain(worker.rate(market, ty.sf.rate(market, native)))
    revised = rerated['prediction']
    if (any(revised[key] != prediction[key] for key in ENTRY)
            or any(revised['grades'][key] != grades[key] for key in ('dl', 'pt'))):
        return result
    start, end = proof['proposed']
    new_basis = {**(rerated.get('basis') or {}), 'pt_mark': [start, end, *proof['price_band']],
                 'changed_dimensions': [key for key in grades if grades[key] != revised['grades'][key]]}
    return {**result, **rerated, 'basis': new_basis, 'reentered_parent': proof}


def platform_qualification(market, result, worker, retained_platform=None):
    prediction = result['prediction']
    grades = prediction['grades']
    verify_a = grades['pt'] == 'A' and retained_platform is not None
    if grades['dl'] != 'S' or not (verify_a or grades['pt'] == 'B'):
        return result

    at, side = prediction['bar'], prediction['direction']
    ty = worker.ty
    context, spans, _, price = ty.engine.observations(market, at, side)
    if worker.deps.digest(context.dataset) != prediction['entry_sha']:
        raise ValueError('平台重新评估的行情前缀不一致')
    structure = spans.get('selected_structure')
    fallback = None
    if not structure:
        # Agreeing balance envelopes can still retain a letter without a
        # selected price object. Reconstruct the price only at the same entry.
        if 'market' not in market:
            return result
        fallback = fallback_trials_before_launch(market, result, worker, retained_platform, spans)
        if fallback is None:
            return result
        structure = fallback['span']
    basis = result.get('basis', {})
    alternative = price.facts.get('selected_band')
    mark = [*structure, *fallback['controls'][0]['band']] if fallback else basis.get('pt_mark')
    if mark is None and retained_platform is not None:
        mark = retained_platform(worker, market, prediction)
    bound = mark is not None
    if verify_a:
        # Use the band that actually earned A at this entry. A plausible
        # presentation band on a different path cannot disprove that grade.
        if mark is None:
            return result
    elif mark is None:
        band = alternative
        if not band:
            return result
        mark = [*structure, *sorted(band)]
    start, end, low, high = mark
    if not 0 <= start <= end <= at or start != structure[0]:
        return result

    launch = result['ty_observation']['launch']
    if launch is None or launch > at:
        frame = ty.frame(market['bars'][:at + 1], side)
        launch = frame['launch'] if frame else at
    stop = min(launch, end + 1)
    recovered = None
    if stop - start < 90:
        # A short PT window alone cannot disqualify an otherwise accepted DL.
        # Recover and measure the larger price structure before counting it.
        if not bound or not {'market', 'bars'} <= market.keys():
            return result
        recovered = recovered_waiting_platform(market['bars'], start, stop, at,
                                               (low, high), side, market['market'])
        if recovered is None:
            return result
        start = recovered['span'][0]
        mark = [*recovered['span'], low, high]
    if bound and recovered is None:
        # This branch disqualifies a confirmed setup. If the closing price
        # has not passed the whole selected band, the intended entry may
        # refer to a different price zone and needs separate evidence.
        sign = 1 if side == 'long' else -1
        edge = max(sign * low, sign * high)
        bars = market['bars']
        if sign * bars[launch - 1]['Close'] > edge or sign * bars[at]['Close'] <= edge:
            return result
    recovery = None
    if bound and recovered is None and fallback is None and 'market' in market:
        recovery = unconfirmed_platform_recovery(market['bars'], start, stop, at,
                                                 (low, high), side, market['market'], alternative)
        if recovery is None:
            recovery = recovery_before_adjustment(
                market['bars'], start, stop, at, (low, high), side, market['market'],
                alternative, result['ty_observation'])
            if recovery:
                stop = recovery['adjustment'][0]
    if fallback:
        rounds = [[group[0][0], group[-1][1]] for group in fallback['controls'][0]['groups']]
    elif recovered:
        rounds = recovered['rounds']
    elif recovery:
        rounds = recovery['evaluated']['rounds']
    else:
        rounds = completed_platform_rounds(market['bars'], start, stop, (low, high), side)
        if len(rounds) >= 3:
            return result
        if bound and alternative and len(completed_platform_rounds(
                market['bars'], start, stop, alternative, side)) >= 3:
            return result

    fixed = worker.deps.with_reference_letters
    try:
        recovered_parent = recovered['span'] if recovered else None
        with use_recovered_parent(ty.engine, prediction, recovered_parent):
            menu = ty.engine.menu(market)
            if recovered:
                native = worker.deps.at(ty.bank, market, menu, (at, side))
                if (any(native[key] != prediction[key] for key in ENTRY)
                        or any(native['grades'][dim] != grades[dim] for dim in ('dl', 'lk'))):
                    return result
            control = fixed(ty.bank, market, menu, prediction, {key: grades[key] for key in ('pt', 'lk')})
            if not control['effective'] or any(control['result'][key] != prediction[key] for key in ENTRY):
                return result
            control_grades = control['result']['grades']
            control_fields = ('dl', 'pt', 'lk') if bound else tuple(grades)
            if any(control_grades[key] != grades[key] for key in control_fields):
                return result
            trial = fixed(ty.bank, market, menu, prediction, {'pt': 'C', 'lk': grades['lk']})
    except AssertionError as error:
        if ty.editor.__globals__['unsupported_control'](error):
            return result
        raise
    if not trial['effective']:
        return result

    updated = trial['result']
    if (any(updated[key] != prediction[key] for key in ENTRY)
            or any(updated['grades'][key] != grades[key] for key in ('dl', 'lk'))
            or updated['grades']['pt'] != 'C'
            or any(updated['grades'][key] != '不适用' for key in ('sf', 'ty', 'dn'))):
        return result
    entry = {key: prediction[key] for key in ENTRY}
    changed = list(dict.fromkeys((*basis.get('changed_dimensions', ()), 'pt', 'sf', 'ty', 'dn')))
    line = f'同一价带在启动前完成 {len(rounds)} 轮试价与退离，未达到三轮。'
    if fallback:
        first, last = fallback['span']
        line = (f'在 K{first+1}–K{last+1} 的共同整理段，两种起点均只确认两轮试价。'
                f'K{fallback["launch"]+1} 起的连续推进不补第三轮。')
    elif recovered:
        a, b = recovered['span']
        line = f'在复核整理段 K{a+1}–K{b+1} 核对原价带与同段候选，两条价带均只完成两轮独立试价。'
    elif recovery:
        first, last = recovery['evaluated']['reset']
        line = f'原价带在 K{first+1}–K{last+1} 实体穿越后，只完成 {len(rounds)} 轮独立回试，未达到两轮恢复要求。同段候选也未恢复。'
        if recovery.get('adjustment'):
            first, last = recovery['adjustment']
            line += f'K{first+1}–K{last+1} 属于本次启动前的调整，其中触价未重新计入独立试价。'
    return {**result, 'prediction': updated, 'pt_rounds': rounds, 'pt_window': [start, stop - 1],
            **({'joint_platform': recovered} if recovered else {}),
            'sf_observation': {**entry, 'sf': '不适用'},
            'ty_observation': {**entry, 'ty': '不适用', 'span': None, 'launch': None},
            'ty_reason': None, 'dn_reason': None,
            'basis': {**basis, 'changed_dimensions': changed, 'pt_mark': mark,
                      'pt_line': line, **({'pt_recovery': recovery} if recovery else {}),
                      **({'pt_prelaunch': fallback} if fallback else {})}}


def unstarted_opposing_tail(market, result, worker, retained_platform):
    prediction, tail = result['prediction'], result['ty_observation']
    grades = prediction['grades']
    at = prediction['bar']
    span = tail['span']
    if (retained_platform is None or grades['sf'] != '2nd' or grades['dn'] != '待定'
            or grades['pt'] not in PASSING or tail['launch'] != at
            or not span or span[1] != at - 1):
        return False
    bars = market['bars']
    last = bars[at]
    sign = 1 if prediction['direction'] == 'long' else -1
    if sign * last['Close'] >= min(sign * last['Open'], *(sign * bar['Close'] for bar in bars[span[0]:at])):
        return False

    mark = (result.get('basis') or {}).get('pt_mark')
    if mark is None:
        mark = retained_platform(worker, market, prediction)
    if not mark:
        return False
    near = min(sign * mark[2], sign * mark[3])
    # A rejected launch is still on the origin side of the qualified band.
    favorable_wick = last['High'] if sign == 1 else last['Low']
    return sign * favorable_wick < near


def standard_tail(market, result, worker, retained_platform=None):
    prediction, observed = result['prediction'], result['ty_observation']
    grades = prediction['grades']
    if grades['ty'] not in PASSING or any(prediction[key] != observed[key] for key in ENTRY):
        return result

    ty = worker.ty
    frame = ty.frame(market['bars'][:prediction['bar'] + 1], prediction['direction'])
    if frame is None:
        return result

    grade, index, span = observed['ty'], None, observed['span']
    reason = result.get('ty_reason')
    opposing = grade in PASSING and unstarted_opposing_tail(market, result, worker, retained_platform)
    if opposing:
        grade, span = '不适用', None
        reason = '末根向反方向收出原尾部，整根仍在已判定价带的来向一侧，当前启动尚未发生。'
    elif grade in PASSING:
        if not span or span[1] - span[0] + 1 >= 4 or observed['launch'] != frame['launch']:
            return result
        grade, span = 'C', None
        for candidate_index, candidate in enumerate(frame['candidates']):
            left, right = candidate['span']
            if right != observed['span'][1] or right - left != 3:
                continue
            alternative = ty.predict(candidate['facts14'])
            if alternative in PASSING:
                grade, index, span = alternative, candidate_index, candidate['span']
            else:
                span = candidate['span']
            break
        if span is None:
            return result
        reason = ('同一次启动使用已复核的四根尾部。' if grade in PASSING else
                  '三根候选未取得标准资格，扩回同一次启动的四根仍不合格。')
        last = market['bars'][prediction['bar']]
        sign = 1 if prediction['direction'] == 'long' else -1
        if (grade == 'C' and grades['sf'] == '2nd' and grades['dn'] == '待定'
                and sign * (last['Close'] - last['Open']) <= 0):
            grade, span = '不适用', None
            reason = '二次释放后仅有三根候选，末根未向预期方向启动，继续等待调整。'
    elif grade not in ('C', '未形成') or not reason:
        return result

    def menu():
        return ty.engine.menu(market)

    revised = ty.editor(market, prediction, frame, menu, grade=grade, index=index,
                        override=index is not None, exact=True)
    if revised is None and index is not None:
        # The installed DN head can change only DN after the earlier TY
        # chain. Use that chain's own control for the fixed-window test.
        edits = {key: grades[key] for key in ('pt', 'lk', 'sf')}
        try:
            control = worker.deps.with_reference_letters(ty.bank, market, menu(), prediction, edits)
        except AssertionError as error:
            if ty.editor.__globals__['unsupported_control'](error):
                return result
            raise
        original_tail = control['result']
        if (control['effective'] and all(original_tail[key] == prediction[key] for key in ENTRY)
                and all(original_tail['grades'][key] == grades[key] for key in ('dl', 'pt', 'lk', 'sf', 'ty'))):
            revised = ty.editor(market, original_tail, frame, menu, grade=grade, index=index,
                                override=True, exact=True)
    if revised is None:
        return result
    if opposing and (any(revised['grades'][key] != grades[key] for key in ('dl', 'pt', 'lk', 'sf'))
                     or any(revised['grades'][key] != '不适用' for key in ('ty', 'dn'))):
        return result

    tail = {**observed, 'ty': grade, 'span': span, 'launch': observed['launch'] if span else None}
    dn_reason = None
    if grade in PASSING and revised['grades']['dn'] in PASSING:
        context, _, _, price = ty.engine.observations(market, revised['bar'], revised['direction'])
        if worker.deps.digest(context.dataset) != revised['entry_sha']:
            raise ValueError('动能重新评估的行情前缀不一致')
        dn_grade, dn_reason = worker.apply_dn(market, revised, tail, price.facts.get('selected_band'))
        if dn_reason:
            revised = {**revised, 'grades': {**revised['grades'], 'dn': dn_grade}}
    basis = result.get('basis') or {}
    return {**result, 'prediction': revised, 'ty_observation': tail, 'ty_reason': reason,
            'dn_reason': dn_reason,
            'basis': {**basis, 'changed_dimensions': list(dict.fromkeys((*basis.get('changed_dimensions', ()), 'ty', 'dn')))},
            'previous_ty_observation': observed}


def install(runtime, release_candidate, retained_platform):
    from functools import lru_cache

    namespace = runtime['rate'].__globals__
    previous = namespace['load_candidate']

    @lru_cache(maxsize=1)
    def load():
        evaluate, digest = previous()
        from 完整窗口介入 import upstream

        def check(job):
            result = evaluate(job)
            original = result['new']
            market = job['chart']
            worker = upstream.clock.runtime()
            with worker.deps.threadpool_limits(limits=1):
                parent = rescore_reentered_parent(market, original, worker, retained_platform)
                if parent is original:
                    parent = rescore_waiting_platform(market, parent, worker, retained_platform)
                scope = parent.get('reentered_parent')
                price = parent.get('reselected_platform')
                binding = (use_selected_band(worker.ty.engine, worker, parent['prediction'], price) if price else
                           use_recovered_parent(worker.ty.engine, parent['prediction'], scope['proposed'] if scope else None))
                with binding:
                    platform = platform_qualification(market, parent, worker, retained_platform)
                    release = release_candidate(market, platform, worker, retained_platform)
                    revised = standard_tail(market, release, worker, retained_platform)
            if any(revised['prediction'][key] != original['prediction'][key] for key in ENTRY):
                raise ValueError('资格复核改变了原评估收线或方向')
            return result if revised is original else {**result, 'new': revised}

        return check, digest

    namespace['load_candidate'] = load
