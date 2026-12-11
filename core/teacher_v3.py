"""Frozen-input V3 evidence inference. Code computes facts from model-selected ranges."""

from hashlib import sha256
import json
from math import isfinite
from statistics import median


VERSION = 'teacher-v3-batch-1'
DIMENSIONS = ('DL', 'PT', 'LK', 'SF', 'TY', 'DN')
FIELDS = ('Open', 'High', 'Low', 'Close')
CONTOUR_OBSERVATIONS = (
    'early_steep', 'tail_direct_up', 'left_shoulder_weak',
    'right_adjustment_sufficient', 'split_contour', 'early_loose',
    'tail_weak', 'upper_location_requirement_unmet',
)
CHOICES = {
    'DL': {'main': ('range',), 'rear': ('range',)},
    'PT': {'relation': ('borrow_earlier', 'lower_earlier_and_retest', 'current_enough'),
           'reference': ('range',), 'anchor': ('bar',), 'retests': ('bars',), 'overshoot': ('bar',)},
    'LK': {'issues': ('flags', *CONTOUR_OBSERVATIONS), 'window': ('range',)},
    'SF': {'release': ('range',), 'adjustment': ('range',),
           'release_extent': ('complete', 'incomplete', 'none'),
           'adjustment_quality': ('sufficient', 'insufficient'), 'tail_complete': ('yes', 'no')},
    'TY': {'balance': ('range',), 'push': ('bar',)},
    'DN': {'event': ('launch', 'continuation', 'unrelated'),
           'strength': ('qualifying', 'insufficient'), 'threshold': ('bar',),
           'threshold_field': ('Open', 'High', 'Low', 'Close')},
}


def fingerprint(value):
    return sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                             separators=(',', ':')).encode()).hexdigest()


def validate_input(frozen):
    dataset = frozen['dataset']
    bars = dataset['bars']
    if (fingerprint(dataset) != frozen['sha256'] or not bars
            or dataset['period'] != '1h' or dataset['bar_time_convention'] != 'exchange_local_bar_end'
            or bars[-1]['time'] != dataset['cutoff']):
        raise ValueError('invalid frozen hourly input')
    previous = ''
    for idx, row in enumerate(bars):
        values = [row[key] for key in FIELDS]
        opened, high, low, closed = values
        if (row['id'] != idx or row['time'] <= previous
                or not all(type(v) in (int, float) and isfinite(v) for v in values)
                or not 0 < low <= min(opened, closed) <= max(opened, closed) <= high):
            raise ValueError('invalid candle or ordering in frozen input')
        previous = row['time']
    return dataset


def dimension_schema(dimensions, last):
    def field(choices):
        kind = choices[0]
        bar = {'type': 'integer', 'minimum': 0, 'maximum': last}
        if kind == 'bar':
            return {'anyOf': [bar, {'type': 'null'}]}
        if kind in ('range', 'bars'):
            return {'type': ['array', 'null'], 'items': bar, 'minItems': 2 if kind == 'range' else 0,
                    'maxItems': 2 if kind == 'range' else 8}
        if kind == 'flags':
            return {'type': ['array', 'null'], 'items': {'enum': list(choices[1:])}, 'maxItems': 8}
        return {'enum': [None, *choices]}

    return {name: object_schema({key: field(choices) for key, choices in CHOICES[name].items()})
            for name in dimensions}


def terminal_balance_candidates(bars, direction, *, observation_is_launch=True):
    """Propose the contraction before the action, with any intervening retreat kept separate."""
    if len(bars) < 12 or direction not in ('long', 'short'):
        raise ValueError('terminal balance needs a history and a known direction')
    sign = 1 if direction == 'long' else -1
    push = len(bars)-1
    retreat = push-1
    while (retreat >= push-6 and sign*(bars[retreat]['Close']-bars[retreat-1]['Close']) < 0
           and sign*(bars[retreat]['Close']-bars[retreat]['Open']) < 0):
        retreat -= 1
    if observation_is_launch:
        endings = {'adjacent': push-1}
        if push-1-retreat >= 2:
            endings['before_retreat'] = retreat
    else:
        endings = {'through_cutoff': push, 'before_cutoff': push-1}

    candidates = {}
    for role, end in endings.items():
        nearby = []
        for length in range(2,8):
            start = end-length+1
            if start <= 0:
                continue
            rows = bars[start:end+1]
            sizes = [abs(row['Close']-row['Open']) for row in rows]
            left = abs(bars[start-1]['Close']-bars[start-1]['Open'])
            if max(sizes) == 0:
                continue
            nearby.append({
                'balance': [start,end],
                'left_body': left,
                'largest_body': max(sizes),
                'boundary_contrast': round(left/max(sizes),8),
                'net_close_move': round(rows[-1]['Close']-rows[0]['Close'],8),
                'max_wick_span': round(max(row['High']-row['Low'] for row in rows),8),
                'gap_before_action': push-end-1 if observation_is_launch else None,
            })
        if nearby:
            best = max(nearby,key=lambda candidate:candidate['boundary_contrast'])
            if best['left_body'] > best['largest_body']:
                candidates[role] = best
    return {'action':push if observation_is_launch else None, 'candidates':candidates}


def resolve_terminal_balance_roles(bars, direction):
    """Exclude an adjacent candidate only if it belongs to a directional retreat."""
    measured = terminal_balance_candidates(bars, direction)
    roles = measured['candidates']
    if 'adjacent' not in roles or 'before_retreat' not in roles:
        return measured

    start = roles['before_retreat']['balance'][1] + 1
    end = measured['action'] - 1
    sign = 1 if direction == 'long' else -1
    retreat = bars[start:end+1]
    range_moves_with_retreat = all(
        sign * (right['High'] - left['High']) <= 0
        and sign * (right['Low'] - left['Low']) <= 0
        for left, right in zip(retreat, retreat[1:])
    )
    adjacent_owned_by_retreat = start <= roles['adjacent']['balance'][0]
    if range_moves_with_retreat and adjacent_owned_by_retreat:
        measured['retreat'] = {
            'range': [start, end],
            'opens': [row['Open'] for row in retreat],
            'closes': [row['Close'] for row in retreat],
            'excluded_balance': roles.pop('adjacent')['balance'],
        }
    return measured


def contour_windows(bars, direction, *, through_cutoff=False):
    """Measure the visible path on multiple scales up to the observation candle."""
    if len(bars) < 12 or direction not in ('long', 'short'):
        raise ValueError('contour review needs history and a known direction')
    observation = len(bars) - 1
    end = observation if through_cutoff else observation - 1
    windows = {}
    for name, size in (('wide', 340), ('recent', 125), ('tail', 50)):
        start = max(0, end + 1 - size)
        if any(window['range'][0] == start for window in windows.values()):
            continue
        rows = bars[start:end + 1]
        high = max(row['High'] for row in rows)
        low = min(row['Low'] for row in rows)
        scale = median(row['High'] - row['Low'] for row in rows)
        windows[name] = {
            'range': [start, end], 'max_high': high, 'min_low': low,
            'typical_range': scale, 'last_close': rows[-1]['Close'],
            'strongest_bodies': sorted(
                range(start, end + 1),
                key=lambda index: abs(bars[index]['Close']-bars[index]['Open']), reverse=True,
            )[:4],
        }
    return windows


def terminal_price_departures(bars, direction):
    """Describe recent closed-candle departures and keep both endpoint conventions."""
    if len(bars) < 30 or direction not in ('long', 'short'):
        raise ValueError('price departure needs history and a known direction')
    sign = 1 if direction == 'long' else -1
    edge = 'High' if sign == 1 else 'Low'
    candidates = []
    for index in range(len(bars)-5, len(bars)):
        bar = bars[index]
        last_close = bars[index-1]['Close']
        references = {}
        for size in (4, 12, 24, 48):
            if index < size:
                continue
            prior = bars[index-size:index]
            outmost = max(prior, key=lambda row: sign*row[edge])
            level = outmost[edge]
            close_beyond = sign*(bar['Close']-level)
            if close_beyond > 0:
                references[str(size)] = {
                    'bar':outmost['id'], 'price':level,
                    'close_beyond':round(close_beyond,8),
                    'body_crossed':sign*(bar['Open']-level) < 0,
                    'opened_beyond_after_gap':sign*(bar['Open']-level) > 0 and sign*(last_close-level) <= 0,
                }
        if references:
            candidates.append({'observation':index, 'time':bar['time'],
                               'body_with_direction':round(sign*(bar['Close']-bar['Open']),8),
                               'pre_event_last_bar':index-1, 'measured_through_event':index,
                               'references':references})
    return {'last_closed_bar':len(bars)-1,'departures':candidates}


def _settling_groups(bars, first, last):
    """Find stretches where closes move to a new price area and the open meets it."""
    groups = []
    for index in range(first, last+1):
        sides = {'below':0, 'above':0}
        for size in (6,8,12):
            before, after = bars[index-size:index], bars[index:index+size]
            closes = sorted(row['Close'] for row in after)
            low, high = closes[1], closes[-2]
            opening = after[0]['Open']
            typical = median(row['High']-row['Low'] for row in (*before,*after))
            tolerance = max(abs(low),abs(high),1)*1e-10
            if typical <= 0 or max(0,low-opening,opening-high) > typical+tolerance:
                continue
            below = sum(row['Close'] < low-tolerance for row in before)
            above = sum(row['Close'] > high+tolerance for row in before)
            for side, count in (('below',below),('above',above)):
                sides[side] += count/size >= .6
        for side, votes in sides.items():
            if votes < 2:
                continue
            if groups and groups[-1]['side'] == side and groups[-1]['range'][1] == index-1:
                groups[-1]['range'][1] = index
            else:
                groups.append({'range':[index,index], 'side':side})
    return groups


def structure_transition_families(bars):
    """Propose a limited set of price-regime transitions for visual review."""
    end = len(bars)-1
    first = max(24, end-235)
    buckets = {}
    for start in range(first, end-24):
        evidence = []
        for width in (8,12,24):
            before, after = bars[start-width:start-1], bars[start:start+width]
            left = [min(row['Low'] for row in before), max(row['High'] for row in before)]
            right = [min(row['Low'] for row in after), max(row['High'] for row in after)]
            width_max = max(left[1]-left[0], right[1]-right[0])
            if width_max <= 0:
                continue
            shared = max(0, min(left[1],right[1])-max(left[0],right[0]))/width_max
            left_away = sum(not right[0]<=row['Close']<=right[1] for row in before)/len(before)
            right_away = sum(not left[0]<=row['Close']<=left[1] for row in after)/len(after)
            typical = median(row['High']-row['Low'] for row in before)
            crossing = abs(bars[start-1]['Close']-bars[start-1]['Open'])/typical if typical > 0 else 0
            evidence.append({'width':width, 'before_band':left, 'after_band':right,
                             'before_closes_outside_after':round(left_away,6),
                             'after_closes_outside_before':round(right_away,6),
                             'overlap_of_larger_band':round(shared,6),
                             'contrast':round(left_away + right_away + (1-shared)/2 + min(crossing,2)/5,6)})
        if evidence:
            score = sum(row['contrast'] for row in evidence)/len(evidence)
            buckets.setdefault((end-start-25)//40, []).append((score, start, evidence))
    retained = []
    for rows in buckets.values():
        strongest = max(rows)
        retained.append(strongest)
        separated = [row for row in rows if abs(row[1]-strongest[1]) >= 10]
        if separated:
            retained.append(max(separated))
    groups = _settling_groups(bars,first,end-24)
    result = {}
    for index,(_,start,evidence) in enumerate(sorted(retained,key=lambda row:row[1]),1):
        left, right = max(first,start-6), min(end-24,start+6)
        local_groups = [group for group in groups if group['range'][0]<=right and group['range'][1]>=left]
        if local_groups:
            left = min(left, max(start-10,min(group['range'][0] for group in local_groups)))
            right = max(right, min(start+10,max(group['range'][1] for group in local_groups)))
        result[f'B{index}'] = {'center':start, 'start_range':[left,right],
                              'before':bars[start-1]['time'], 'after':bars[start]['time'],
                              'evidence':evidence, 'settling_groups':local_groups}
    return result


def dl_interval_candidates(bars, direction):
    """Bind each onset neighborhood to a specific frozen right endpoint."""
    transitions = structure_transition_families(bars)
    terminal = terminal_price_departures(bars, direction)
    last_bar = terminal['last_closed_bar']
    right_ends = {last_bar: [{'role': 'frozen_cutoff'}]}
    for departure in terminal['departures']:
        for field in ('pre_event_last_bar', 'measured_through_event'):
            endpoint = departure[field]
            right_ends.setdefault(endpoint, []).append({
                'role': field, 'event_bar': departure['observation'],
                'reference_sizes': list(departure['references']),
            })
    candidates = {}
    for family, transition in transitions.items():
        left, right = transition['start_range']
        for end, roles in sorted(right_ends.items()):
            if left >= end:
                continue
            candidates[f'{family}:{end}'] = {
                'transition': family,
                'start_range': [left, min(right, end - 1)],
                'end': end,
                'end_roles': roles,
            }
    return {'transitions': transitions, 'candidates': candidates}


def review_contour_claims(bars, window, claims):
    """Keep the stated observations, their exact witness intervals and undecided items."""
    if set(claims) != set(CONTOUR_OBSERVATIONS):
        raise ValueError('contour response omitted an observation')
    first, last = window
    if not 0 <= first < last < len(bars):
        raise ValueError('contour is outside the frozen chart')
    validated = {}
    for name, claim in claims.items():
        state, witness, reason = (claim[key] for key in ('state', 'witness', 'reason'))
        if state not in ('yes', 'no', 'unclear') or not isinstance(reason, str):
            raise ValueError('invalid contour observation')
        if state == 'unclear':
            validated[name] = {'state': state, 'reason': reason, 'witness': None}
            continue
        if (not isinstance(witness, list) or len(witness) != 2
                or any(type(index) is not int for index in witness)
                or not first <= witness[0] <= witness[1] <= last or not reason.strip()):
            validated[name] = {'state': 'unclear', 'reason': 'witness is outside the selected view', 'witness': None}
            continue
        start, end = witness
        checked = bars[start:end+1]
        validated[name] = {
            'state': state, 'witness': witness, 'reason': reason,
            'range_low': min(row['Low'] for row in checked), 'range_high': max(row['High'] for row in checked),
            'first_close': checked[0]['Close'], 'last_close': checked[-1]['Close'],
        }
    return validated


def object_schema(fields):
    return {'type': 'object', 'properties': fields, 'required': list(fields), 'additionalProperties': False}


def inspect_claim(name, reported, bars, direction):
    """Return checked local evidence and structured gaps for one dimension."""
    last = len(bars)-1
    fields = CHOICES[name]
    if not isinstance(reported, dict) or set(reported) != set(fields):
        raise ValueError('dimension fields are incomplete')
    for key, value in reported.items():
        if value is None:
            continue
        kind, *options = fields[key]
        if kind == 'bar':
            if type(value) is not int or not 0 <= value <= last:
                raise ValueError(f'{key} bar is outside frozen input')
        elif kind in ('range', 'bars'):
            if (not isinstance(value, list) or any(type(i) is not int or not 0 <= i <= last for i in value)
                    or value != sorted(set(value)) or len(value) > 8
                    or (kind == 'range' and len(value) != 2)):
                raise ValueError(f'invalid {key} coordinates')
        elif kind == 'flags':
            if (not isinstance(value, list) or any(v not in options for v in value)
                    or len(value) != len(set(value))):
                raise ValueError('invalid contour claims')
        elif value not in (kind, *options):
            raise ValueError(f'unknown {key} claim')
    sign = 1 if direction == 'long' else -1
    facts = {}
    for key, field in fields.items():
        if field[0] == 'range' and reported[key] is not None:
            start, end = reported[key]
            facts[key] = {'count': end-start+1, 'start': bars[start]['time'], 'end': bars[end]['time'],
                          'net_close': round(bars[end]['Close']-bars[start]['Close'], 8)}
    if name == 'DL' and reported['main'] and reported['rear']:
        main, rear = reported['main'], reported['rear']
        if not main[0] <= rear[0] < rear[1] <= main[1]:
            raise ValueError('rear window is not part of the proposed structure')
    elif name == 'PT' and reported['relation'] not in (None, 'current_enough'):
        ref, anchor, tests, spike = (reported[k] for k in ('reference', 'anchor', 'retests', 'overshoot'))
        if ref is None or ref[-1] >= last or anchor is None or not ref[0] <= anchor <= ref[-1]:
            raise ValueError('missing earlier platform interval')
        if reported['relation'] == 'lower_earlier_and_retest':
            if (not tests or len(tests) < 2 or spike is None or not ref[-1] < spike < tests[0]
                    or tests[-1] >= last or any(a+1 >= b for a, b in zip(tests, tests[1:]))):
                raise ValueError('retests do not follow a distinct prior overshoot')
            field = 'High' if direction == 'long' else 'Low'
            extreme = sign*bars[spike][field]
            reference = sign*bars[anchor][field]
            width = median(row['High']-row['Low'] for row in bars[max(0, anchor-20):anchor+1]) * 0.35
            if extreme <= reference or not all(
                    extreme > sign*bars[index][field] >= reference-width and
                    bars[index]['Low']-width <= bars[anchor][field] <= bars[index]['High']+width
                    for index in tests):
                raise ValueError('the claimed overshoot does not precede lower retest extremes')
            facts['price_anchor'] = bars[anchor][field]
    elif name == 'SF':
        release, adjustment = reported['release'], reported['adjustment']
        if adjustment and (not release or release[-1] >= adjustment[0]):
            raise ValueError('release and adjustment are not ordered')
        if reported['adjustment_quality'] is not None and not adjustment:
            raise ValueError('adjustment quality without an observed interval')
        if reported['release_extent'] in ('complete', 'incomplete') and not release:
            raise ValueError('release claim without an observed interval')
    elif name == 'TY':
        selected, push = reported['balance'], reported['push']
        if selected and push is not None:
            if push <= selected[-1]:
                raise ValueError('the push overlaps the consolidation')
            facts['gap_before_push'] = push-selected[-1]-1
    elif name == 'DN':
        row = bars[-1]
        facts['observed_bar'] = last
        facts['body_in_direction'] = round(sign*(row['Close']-row['Open']), 8)
        facts['opening_gap'] = round(row['Open']-bars[-2]['Close'], 8)
        if reported['event'] in ('launch', 'continuation') and facts['body_in_direction'] <= 0:
            raise ValueError('selected action contradicts the declared direction')
        index, field = reported['threshold'], reported['threshold_field']
        if (index is None) != (field is None):
            raise ValueError('price reference is incomplete')
        if index is not None:
            if index >= last:
                raise ValueError('price reference must precede the observed action')
            level = bars[index][field]
            facts['threshold'] = level
            facts['reaches_threshold'] = (row['High'] >= level if sign == 1 else row['Low'] <= level)
            if reported['strength'] == 'qualifying' and not facts['reaches_threshold']:
                raise ValueError('stated strength contradicts the selected price reference')
    return {'claim': reported, 'facts': facts}


def combine(frozen, packet, reply):
    dataset = validate_input(frozen)
    if (set(reply) != {'binding', 'dimensions'} or reply['binding'] != packet['binding']
            or set(reply['dimensions']) != set(packet['dimensions'])
            or packet['direction'] not in ('long', 'short')):
        raise ValueError('model response is not bound to the requested dimensions')
    dimensions = {}
    for name, reported in reply['dimensions'].items():
        try:
            dimensions[name] = inspect_claim(name, reported, dataset['bars'], packet['direction'])
        except (TypeError, ValueError) as error:
            dimensions[name] = {'claim': None, 'facts': {}, 'conflict': str(error)}
    dl = (dimensions.get('DL') or {}).get('claim') or {}
    pt = (dimensions.get('PT') or {}).get('claim') or {}
    if dl.get('main') and pt.get('relation') == 'borrow_earlier' and pt['anchor'] >= dl['main'][0]:
        dimensions['PT'] = {'claim': None, 'facts': {}, 'conflict': 'borrowed level is within this mother window'}
    return {'version': VERSION, 'input_sha256': frozen['sha256'], 'cutoff': dataset['cutoff'],
            'direction': packet['direction'], 'dimensions': dimensions}
