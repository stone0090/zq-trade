"""Measure DN only against observations independently bound to a prior price band."""

from collections import Counter, defaultdict
from math import isfinite
from statistics import median

from core.teacher_v3_release import confirmation_clock, fixed_confirmation_packet


PRIOR_WINDOWS = (5, 10)


CHECKED_FIELDS = (
    'id', 'time', 'ohlc', 'phase', 'known_departure_bar', 'range_contact', 'close_beyond',
    'same_bar_contact_and_close_beyond', 'body_through_outer_edge', 'body_through_entire_band',
    'open_gap_past_edge', 'body_move_in_direction',
)


CONTEXT = 128


COMPARISONS = {
    'fresh_entity': ('qualifying', 'strong_launch_check'),
    'small_extra_after_first_move': ('insufficient', 'small_continuation_check'),
    'gap_small_entity': ('insufficient', 'gap_without_thrust_check'),
}


def contact_evidence(bars, band, start, end, side):
    """Return consecutive range contacts, with body traversal measured separately."""
    lo, hi = band
    if not (isfinite(lo) and isfinite(hi) and 0 < lo <= hi):
        raise ValueError('invalid price band')
    if side not in ('long','short') or not 0 <= start <= end < len(bars):
        raise ValueError('invalid chronology')
    near, far, sign = (lo,hi,1) if side=='long' else (hi,lo,-1)
    episodes = []
    previous_end = start - 1
    for i in range(start,end+1):
        row = bars[i]
        if row['High'] < lo or row['Low'] > hi:
            continue
        if i != previous_end+1 or not episodes:
            episodes.append({'span':[i,i],'extreme_bar':i,'close_origin':[],
                             'close_beyond':[],'body_across':[]})
        item = episodes[-1]
        item['span'][1] = i
        extreme = 'High' if side=='long' else 'Low'
        if sign*(row[extreme]-bars[item['extreme_bar']][extreme])>0:
            item['extreme_bar'] = i
        if sign*(row['Close']-near)<0:
            item['close_origin'].append(i)
        if sign*(row['Close']-far)>0:
            item['close_beyond'].append(i)
        if (row['Open'] < lo and row['Close'] > hi) or (row['Open'] > hi and row['Close'] < lo):
            item['body_across'].append(i)
        previous_end = i
    return {str(e['span'][0]):e for e in episodes}


def contact_episode_facts(bars, zone, episodes, known_end, side):
    lo,hi=zone
    if side not in ('long','short') or not (isfinite(lo) and isfinite(hi) and 0<lo<=hi):
        raise ValueError('invalid band')
    if not 0<=known_end<len(bars):
        raise ValueError('invalid reference cutoff')
    sign=1 if side=='long' else -1
    outer=hi if side=='long' else lo
    away=lo if side=='long' else hi
    previous=-2
    result=[]
    for a,z in episodes:
        if not previous+1<a<=z<=known_end:
            raise ValueError('touches must be separated and known before review')
        facts={'episode':[a,z],'directional_body_crosses':[],
               'counter_direction_body_reentries':[],'touch_bodies_stayed_on_origin_side':[],
               'closes_beyond_outer_edge':[],'bar_ends':[]}
        for i in range(a,z+1):
            b=bars[i]
            if not b['Low']<=hi or not b['High']>=lo:
                raise ValueError('episode does not touch the band')
            o,c=(sign*(b[k]-outer) for k in ('Open','Close'))
            if o<=0<c:
                facts['directional_body_crosses'].append(i)
            if c<=0<o:
                facts['counter_direction_body_reentries'].append(i)
            if max(sign*(b[k]-away) for k in ('Open','Close'))<=0:
                facts['touch_bodies_stayed_on_origin_side'].append(i)
            if c>0:
                facts['closes_beyond_outer_edge'].append(i)
            facts['bar_ends'].append(b['time'])
        result.append(facts)
        previous=z
    return result


def band_events(bars, band, start, end, direction):
    raw = contact_evidence(bars, band, start, end, direction)
    contacts = contact_episode_facts(bars, band, [item['span'] for item in raw.values()], end, direction)
    sign = 1 if direction == 'long' else -1
    outer = band[1 if sign == 1 else 0]
    extreme_field = 'High' if sign == 1 else 'Low'
    previous = start - 1
    events = {}
    for number, contact in enumerate(contacts, 1):
        left, right = contact['episode']
        extreme = raw[str(left)]['extreme_bar']
        events[f'E{number}'] = {
            'span': [left, right], 'time': [bars[left]['time'], bars[right]['time']],
            'extreme': [extreme, bars[extreme][extreme_field]],
            'wick_beyond_edge': sign * (bars[extreme][extreme_field] - outer) > 0,
            'directional_body_crosses': contact['directional_body_crosses'],
            'closes_beyond_edge': contact['closes_beyond_outer_edge'],
            'bars_without_contact_before': left - previous - 1,
        }
        previous = right
    return events


def prior_completed_contacts(bars, band, first, last, direction):
    """Retain observable visits after the last earlier close-through episode."""
    timeline = confirmation_clock(bars, band, [first, last], direction)['bars']
    departures = [row['id'] for row in timeline if row['phase'] == 'first_outside_close']
    latest_departure = max(departures, default=first - 1)
    visits = list(band_events(bars, band, first, last, direction).values())
    result = []
    for index, event in enumerate(visits):
        start, end = event['span']
        if start <= latest_departure or event['closes_beyond_edge']:
            continue
        before = max(latest_departure + 1, visits[index - 1]['span'][1] + 1 if index else first)
        after = visits[index + 1]['span'][0] if index + 1 < len(visits) else last + 1

        def on_origin_side(row):
            return row['High'] < band[0] if direction == 'long' else row['Low'] > band[1]

        prior_away = next((bar for bar in range(start - 1, before - 1, -1) if on_origin_side(bars[bar])), None)
        returned_away = next((bar for bar in range(end + 1, after) if on_origin_side(bars[bar])), None)
        if prior_away is not None and returned_away is not None:
            result.append({'span': [start, end], 'prior_separation': prior_away,
                           'returned_away': returned_away, 'wick_extreme': event['extreme']})
    return {'latest_prior_close_through': max(departures, default=None), 'contacts': result}


def window_candidates(bars, window, direction):
    options = fixed_confirmation_packet(bars, window, direction)['candidates']
    candidates = {}
    for name, candidate in options.items():
        clock = confirmation_clock(bars, candidate['band'], window, direction)
        candidates[name] = {
            'band': candidate['band'], 'prior_witnesses': candidate['witnesses'],
            'chronology': [{key: row[key] for key in CHECKED_FIELDS} for row in clock['bars']],
        }
    return candidates


def supported_roles(candidate, observed):
    history = candidate['chronology']
    now = history[-1]
    if type(observed) is not int or now['id'] != observed:
        raise ValueError('the measured candidate has a different observation')
    roles = []
    if now['phase'] == 'first_outside_close':
        roles.append('launch')
    if now['phase'] == 'outside_continuation':
        roles.append('continuation')
    if now['same_bar_contact_and_close_beyond'] and any(row['close_beyond'] for row in history[:-1]):
        roles.append('pullback_reaction')
    if not now['close_beyond']:
        roles.append('unconfirmed_attempt')
    return roles


def path_evidence(bars, direction):
    end = len(bars) - 1
    collected = {}
    for prior in PRIOR_WINDOWS:
        for candidate in window_candidates(bars, [end - prior, end], direction).values():
            key = tuple(candidate['band']), tuple(candidate['prior_witnesses'])
            if key not in collected:
                collected[key] = {'candidate': candidate, 'prior_windows': []}
            collected[key]['prior_windows'].append(prior)
            collected[key]['candidate'] = candidate
    return {f'G{i}': evidence for i, evidence in enumerate(collected.values(), 1)}


def measure_paths(bars, direction):
    end = len(bars) - 1
    sign = 1 if direction == 'long' else -1
    choices = defaultdict(list)
    seen = set()
    for name, row in path_evidence(bars, direction).items():
        band = tuple(row['candidate']['band'])
        if band in seen:
            continue
        seen.add(band)
        first = max(1, end - CONTEXT)
        clock = confirmation_clock(bars, band, [first, end], direction)['bars']
        event = clock[-1]['known_departure_bar']
        if event not in (end - 1, end):
            continue
        visits = prior_completed_contacts(bars, band, max(1, event - CONTEXT), event - 1, direction)['contacts']
        # A pivot is a price witness. Distinct visits require a full separation between contacts.
        if not visits:
            continue
        choices[event].append({'reference': name, 'band': list(band), 'visits': visits,
                               'observed_phase': clock[-1]['phase']})
    current_body = sign * (bars[end]['Close'] - bars[end]['Open'])
    return {f'E{event}': {
        'departure_bar': event, 'departure_time': bars[event]['time'],
        'role': 'launch' if event == end else 'continuation', 'references': references,
        'comparative_ranges_before_departure': [
            {'window': width, 'median_range': median(b['High'] - b['Low'] for b in bars[event - width:event])}
            for width in (4, 8, 16, 24) if event >= width],
        'current_directional_body': round(current_body, 8),
    } for event, references in sorted(choices.items())}


def measure_body(bars, direction):
    """Compare the observed body with pre-candle ranges, excluding the gap."""
    if direction not in ('long', 'short'):
        raise ValueError('DN evidence requires an explicit direction')
    sign = 1 if direction == 'long' else -1
    bar = bars[-1]
    body = sign * (bar['Close'] - bar['Open'])
    ranges = []
    for size in (4, 8, 16, 24):
        if len(bars) <= size:
            continue
        history = bars[-1 - size:-1]
        ranges.append({'size': size, 'start_bar': history[0]['id'], 'end_bar': history[-1]['id'],
                       'largest_range': max(row['High'] - row['Low'] for row in history)})
    return {'body_in_direction': body, 'prior_ranges': ranges,
            'body_exceeds_all_ranges': len(ranges) == 4 and body > ranges[-1]['largest_range']}


def bound_parent(paths):
    choices = [(name, reference) for name, path in paths.items() for reference in path['references']]
    highest = max((len(reference['visits']) for _, reference in choices), default=0)
    leaders = [(name, reference) for name, reference in choices if len(reference['visits']) == highest]
    if len(leaders) != 1:
        return None
    name, reference = leaders[0]
    return {**reference, 'path': name, 'role': paths[name]['role'], 'departure_bar': paths[name]['departure_bar'],
            'competing_departure_bars': sorted(path['departure_bar'] for path in paths.values()
                                              if path['departure_bar'] != paths[name]['departure_bar'])}


def measure(bars, direction, parent, reference, increment, ranges_before_departure):
    if (reference['band'] != parent['band'] or reference['earlier_departure'] != parent['departure_bar']
            or reference['roles'] != [parent['role']]):
        raise ValueError('DN strength and price evidence must belong to the bound parent')
    observed = bars[-1]['id']
    before = measure_body(bars, direction)
    quiet_ranges = [item['median_range'] for item in ranges_before_departure]
    if not quiet_ranges:
        raise ValueError('no measured history before departure')
    entity = before['body_in_direction']
    sign = 1 if direction == 'long' else -1
    outside = sign * (bars[-1]['Low' if sign == 1 else 'High'] - parent['band'][-1 if sign == 1 else 0]) > 0
    prior_advance = increment['close_beyond_previous_extreme']
    return {'body': before, 'median_ranges_before_departure': quiet_ranges,
            'small_continuation_check': bool(parent['role'] == 'continuation' and parent['departure_bar'] == observed - 1
                                            and outside and 0 < entity < increment['previous_body']
                                            and 0 <= prior_advance < entity),
            'gap_without_thrust_check': bool(parent['role'] == 'launch' and reference['opened_past_band']
                                            and increment['opening_gap'] > entity > 0 and entity <= median(quiet_ranges)),
            'strong_launch_check': bool(parent['role'] == 'launch' and parent['departure_bar'] == observed
                                        and before['body_exceeds_all_ranges']),
            'body_crossed_reference': reference['body_crossed_band'],
            'opened_past_reference': reference['opened_past_band'], 'stayed_beyond_reference': outside}


def fuse(artifact, observation):
    packet, facts = artifact['packet'], artifact['code_only']
    role = packet['parent']['role']
    emitted = observation.get('strength')
    compared = observation.get('comparison')
    # The model chooses whether the observed structure exhibits this relation. It cannot change
    # the episode, merge candles or give a grade from an unmatched physical comparison.
    expected, check = COMPARISONS.get(compared, (None, None))
    strength = emitted if emitted == expected and facts.get(check) else None
    observation_facts = {'observed_bar': packet['observed_bar']}
    return {'claim': {'event': role, 'strength': strength, 'grade': 'C' if strength == 'insufficient' else None},
            'facts': observation_facts}


def physics_trial(artifact):
    """Measure whether the same physical comparisons already give the observed result."""
    supported = [(comparison, strength) for comparison, (strength, check) in COMPARISONS.items()
                 if artifact['code_only'][check]]
    if len(supported) != 1:
        return fuse(artifact, {})
    comparison, strength = supported[0]
    return fuse(artifact, {'strength': strength, 'comparison': comparison})


def measure_increment(bars, direction):
    observed, previous = bars[-1], bars[-2]
    sign, side = (1, 'High') if direction == 'long' else (-1, 'Low')
    increment = {
        'previous_bar': previous['id'],
        'previous_body': round(sign * (previous['Close'] - previous['Open']), 8),
        'current_body': round(sign * (observed['Close'] - observed['Open']), 8),
        'opening_gap': round(sign * (observed['Open'] - previous['Close']), 8),
        'close_beyond_previous_extreme': round(sign * (observed['Close'] - previous[side]), 8),
    }
    references = {}
    for name, evidence in path_evidence(bars, direction).items():
        path = evidence['candidate']
        current = path['chronology'][-1]
        if len(path['prior_witnesses']) < 2 or not current['close_beyond']:
            continue
        references[name] = {
            'band': path['band'], 'past_witnesses': path['prior_witnesses'],
            'roles': supported_roles(path, observed['id']), 'earlier_departure': current['known_departure_bar'],
            'range_contact': current['range_contact'], 'close_beyond_band': current['close_beyond'],
            'body_crossed_band': current['body_through_entire_band'], 'opened_past_band': current['open_gap_past_edge'],
        }
    return increment, references


def momentum_evidence(bars, direction):
    """Return the current physical comparison without choosing the trade side."""
    if len(bars) <= 24:
        return None
    paths = measure_paths(bars, direction)
    parent = bound_parent(paths)
    if parent is None:
        return None
    increment, references = measure_increment(bars, direction)
    reference = references.get(parent['reference'])
    if (not reference or reference['band'] != parent['band']
            or reference['earlier_departure'] != parent['departure_bar']):
        return None
    if reference['roles'] != [parent['role']]:
        return {'claim': {'event': None, 'strength': None, 'grade': None},
                'facts': {'observed_bar': bars[-1]['id']}, 'status': 'ambiguous_event_role',
                'direction': direction, 'parent': parent,
                'observed_reference': reference, 'increment': increment}
    measures = measure(bars, direction, parent, reference, increment,
                       paths[parent['path']]['comparative_ranges_before_departure'])
    prediction = physics_trial({'packet': {'parent': parent, 'observed_bar': bars[-1]['id']},
                               'code_only': measures})
    return {**prediction, 'direction': direction, 'parent': parent,
            'measurements': measures, 'increment': increment}


BREAKS = {'through_toward_opposite', 'through_toward_origin', 'crossed_and_returned'}


def contact_roles(bars, band, start, end, direction):
    """Distinguish an approach and return, a crossing, and an unfinished visit."""
    contacts = contact_evidence(bars, band, start, end, direction)
    lo, hi = band
    origin = 'below' if direction == 'long' else 'above'
    opposite = 'above' if origin == 'below' else 'below'

    def side(row):
        if row['High'] < lo:
            return 'below'
        if row['Low'] > hi:
            return 'above'
        return 'within'

    def body_on_far_side(row, from_side):
        if from_side == 'below':
            return max(row['Open'], row['Close']) > hi
        return min(row['Open'], row['Close']) < lo

    reviewed = {}
    for item in contacts.values():
        first, last = item['span']
        prior = side(bars[first - 1]) if first > start else None
        after = side(bars[last + 1]) if last < end else None
        crossed = [i for i in range(first, last + 1) if prior and body_on_far_side(bars[i], prior)]
        if prior is None or after is None:
            role = 'unbounded_contact'
        elif prior != after:
            role = 'through_toward_opposite' if prior == origin else 'through_toward_origin'
        elif crossed:
            role = 'crossed_and_returned'
        else:
            role = 'origin_side_return' if prior == origin else 'opposite_side_return'
        reviewed[str(first)] = {'span': [first, last], 'role': role,
                                'side_before': prior, 'side_after': after,
                                'previous_bar': first - 1 if prior is not None else None,
                                'next_bar': last + 1 if after is not None else None,
                                'body_reaches_far_side': crossed,
                                'origin_side_closed_beyond': item['close_beyond']}

    gaps = []
    for first in range(start + 1, end + 1):
        before, after = side(bars[first - 1]), side(bars[first])
        if {before, after} == {origin, opposite}:
            gaps.append({'bar': first, 'from': before, 'to': after})
    return {'band': band, 'first': start, 'last': end, 'contacts': reviewed,
            'gap_skips': gaps, 'roles': dict(Counter(row['role'] for row in reviewed.values()))}



def active_phase(timeline):
    """A later traversal or gap ends the preceding group of retests."""
    changes = [row for row in timeline['contacts'].values()
               if row['role'] in BREAKS or row['body_reaches_far_side']]
    changes.extend({'span': [row['bar'], row['bar']], 'role': 'gap_skip'}
                   for row in timeline['gap_skips'])
    reset = max(changes, key=lambda row: row['span'][-1], default=None)
    first_active = reset['span'][-1] + 1 if reset else timeline['first']
    visits = [row for row in timeline['contacts'].values()
              if row['span'][0] >= first_active and row['role'] == 'origin_side_return']
    return reset, visits

