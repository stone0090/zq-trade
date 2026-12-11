"""Review a terminal move against previously tested levels and its own size."""

from statistics import median

from core.teacher_v3_momentum import active_phase, contact_roles
from core.teacher_v3_release import confirmation_clock, historical_levels


HORIZONS = (64, 128, 192)


def reference_history(bars, span, direction):
    """Rank levels only by completed tests available before the reviewed segment."""
    start, end = span
    if not 0 < start <= end < len(bars) or direction not in ('long', 'short'):
        raise ValueError('invalid SF observation window')
    horizons = []
    for width in HORIZONS:
        if start < width:
            continue
        refs = {}
        for name, level in historical_levels(bars, start, direction, history_length=width).items():
            band = level['band']
            timeline = contact_roles(bars, band, start - width, start - 1, direction)
            reset, visits = active_phase(timeline)
            if len(visits) < 2:
                continue
            observed = confirmation_clock(bars, band, span, direction)['bars']
            outside = [bar['id'] for bar in observed if bar['close_beyond']]
            departures = [bar['id'] for bar in observed if bar['phase'] == 'first_outside_close'
                          and (bar['body_through_outer_edge'] or bar['open_gap_past_edge'])]
            refs[name] = {'band': band, 'past_visits': [row['span'] for row in visits],
                          'last_reset': reset['span'] if reset else None,
                          'outside_closes': outside, 'new_departures': departures,
                          'active_departure_at_end': observed[-1]['known_departure_bar']}
        strongest = max((len(ref['past_visits']) for ref in refs.values()), default=0)
        preferred = [name for name, ref in refs.items() if len(ref['past_visits']) == strongest]
        states = set()
        for name in preferred:
            ref = refs[name]
            if ref['active_departure_at_end'] in ref['new_departures']:
                states.add('departed')
            elif not ref['outside_closes']:
                states.add('intact')
            else:
                states.add('unclear')
        state = next(iter(states)) if len(states) == 1 else 'competing' if states else 'missing'
        horizons.append({'history_bars': width, 'history_end': start - 1,
                         'references': refs, 'preferred': preferred, 'state': state})
    return horizons


def small_contiguous_move(bars, span):
    start, end = span
    candles = bars[start:end + 1]
    overlaps = all(left['Low'] <= right['High'] and right['Low'] <= left['High']
                   for left, right in zip(candles, candles[1:]))
    move = abs(candles[-1]['Close'] - candles[0]['Open'])
    typical = [median(b['High'] - b['Low'] for b in bars[start - length:start])
               for length in (16, 32) if start >= length]
    median_range = median(b['High'] - b['Low'] for b in candles)
    passes = (len(candles) >= 4 and overlaps and len(typical) == 2
              and min(typical) > 0 and max(move, median_range) <= min(typical))
    return {'adjacent_ranges_overlap': overlaps, 'net_excursion': move, 'median_range': median_range,
            'preceding_typical_ranges': typical, 'small_move_evidence': passes}


def review_terminal_balance(bars, span, direction):
    references = reference_history(bars, span, direction)
    shape = small_contiguous_move(bars, span)
    states = [row['state'] for row in references]
    used = [state for state in states if state != 'missing']
    motion = ('local_balance' if shape['small_move_evidence'] and states.count('intact') >= 2
              and 'departed' not in states and 'unclear' not in states else None)
    sustained_exit = len(used) >= 2 and all(state == 'departed' for state in used)
    return {'span': list(span), 'motion': motion, 'shape': shape, 'tested_horizons': references,
            'sustained_new_exit_across_tested_horizons': sustained_exit,
            'classification_scope': 'local balance hypothesis and physical exit only, no SF grade'}
