"""Identify the first closed bar of a different session after an unqualified move."""


def session_reprice_after_unqualified_move(bars, point):
    at = point['bar']
    last = len(bars) - 1
    direction = point['direction']
    if (at < 24 or last - at < 5 or direction not in ('long', 'short')
            or point['grades']['dl'] != 'C' or point['group'] != '近两周没机会'):
        return None

    day = bars[at]['time'][:10]
    if (any(row['time'][:10] != day for row in bars[at:last])
            or bars[-1]['time'][:10] == day or bars[at - 1]['time'][:10] == day):
        return None
    sign = 1 if direction == 'long' else -1
    upper, lower = ('High', 'Low') if sign > 0 else ('Low', 'High')
    former_edge = max(sign * row[upper] for row in bars[at - 24:at])
    attempt = bars[at]
    body_start = sign * attempt['Open']
    if (sign * attempt[lower] <= former_edge or sign * attempt['Close'] <= body_start
            or min(sign * row['Close'] for row in bars[at + 1:last]) <= body_start):
        return None

    previous_session_inner = min(sign * row[lower] for row in bars[at + 1:last])
    current = bars[last]
    opening, close = sign * current['Open'], sign * current['Close']
    # Confirm the new prices with both open and close. An overlapping wick
    # can still revisit the old area without undoing the session's repricing.
    if close > body_start or not close < opening < previous_session_inner:
        return None
    return {'earlier_session_first_k': at + 1, 'prior_price_edge': sign * former_edge,
            'previous_session_inner_price': sign * previous_session_inner,
            'current_session_first_k': last + 1, 'current_session_open': current['Open'],
            'current_session_close': current['Close'], 'earlier_move_open': attempt['Open'],
            'earlier_session': day, 'current_session': current['time'][:10]}
