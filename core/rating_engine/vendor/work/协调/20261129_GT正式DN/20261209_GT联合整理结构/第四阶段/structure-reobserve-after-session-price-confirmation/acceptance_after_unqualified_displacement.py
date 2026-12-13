"""Measure confirmed trading after an unqualified displacement."""


def renewed_session_acceptance(bars, point):
    at = point['bar']
    last = len(bars) - 1
    side = point['direction']
    if (at < 24 or last - at < 8 or side not in ('long', 'short')
            or point['grades']['dl'] != 'C' or point['group'] != '近两周没机会'):
        return None
    day = bars[at]['time'][:10]
    if bars[at - 1]['time'][:10] == day:
        return None
    day_end = next((k for k in range(at + 1, last) if bars[k]['time'][:10] != day), None)
    if day_end is None or day_end - at < 3:
        return None
    sign = 1 if side == 'long' else -1
    upper, lower = ('High', 'Low') if sign > 0 else ('Low', 'High')
    attempt = bars[at]
    edge = max(sign * row[upper] for row in bars[at - 24:at])
    opening, old_close = sign * attempt['Open'], sign * attempt['Close']
    if sign * attempt[lower] <= edge or old_close <= opening:
        return None

    revisit = bars[day_end]
    if not (edge < sign * revisit[lower] <= opening < sign * revisit['Open']
            and sign * revisit['Close'] >= old_close):
        return None
    first_session_edge = max(sign * row[upper] for row in bars[at:day_end])
    accepted = [k for k in range(day_end + 1, last + 1) if sign * bars[k][lower] > first_session_edge]
    if accepted[-2:] != [last - 1, last]:
        return None
    first_accepted = next((a for a, b in zip(accepted, accepted[1:]) if b == a + 1), None)
    if first_accepted is None:
        return None
    return {'original_gap_k': at + 1, 'first_session_edge': sign * first_session_edge,
            'retest_at_next_session_k': day_end + 1, 'retested_original_open': attempt['Open'],
            'renewed_acceptance_k': [first_accepted + 1, first_accepted + 2], 'cutoff_k': last + 1}


def same_session_acceptance(bars, point):
    at = point['bar']
    last = len(bars) - 1
    side = point['direction']
    if (at < 24 or not 2 <= last - at <= 4 or side not in ('long', 'short')
            or point['grades']['dl'] != 'C' or point['group'] != '近两周没机会'):
        return None
    day = bars[at]['time'][:10]
    if any(row['time'][:10] != day for row in bars[at:]):
        return None
    sign = 1 if side == 'long' else -1
    upper, lower = ('High', 'Low') if sign > 0 else ('Low', 'High')
    edge = max(sign * row[upper] for row in bars[at - 24:at])
    old = bars[at]
    opened, closed = sign * old['Open'], sign * old['Close']
    if not opened <= edge < closed:
        return None
    final = bars[-2:]
    if not all(sign * row[lower] > closed and sign * row[upper] > sign * old[upper] for row in final):
        return None
    if any(sign * final[1][bound] <= sign * final[0][bound] for bound in (lower, upper)):
        return None
    return {'old_attempt_k': at + 1, 'input_range_edge': sign * edge, 'attempt_close': sign * closed,
            'attempt_extreme': old[upper], 'accepted_ranges_k': [last, last + 1],
            'accepted_ranges': [[row['Low'], row['High']] for row in final]}
