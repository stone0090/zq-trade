"""Identify a new observation after two excursions separated by a real return."""


def expired_unqualified_excursion(bars, point):
    from pandas import DataFrame

    from core.analyzer.structure_cycles import SCALES, confirmed_swings

    at = point['bar']
    last = len(bars) - 1
    side = point['direction']
    if (last - at < 3 or point['grades']['dl'] != 'C' or point['group'] != '近两周没机会'
            or side not in ('long', 'short')):
        return None
    sign = 1 if side == 'long' else -1
    forward = 'high' if sign == 1 else 'low'
    opposing = 'low' if sign == 1 else 'high'
    edge = 'High' if sign == 1 else 'Low'
    initial = bars[at]
    opened, closed = (sign * initial[k] for k in ('Open', 'Close'))
    if closed <= opened:
        return None
    outer = sign * initial[edge]

    frame = DataFrame(bars)
    coarse, comparison = [
        {(k, role): seen for k, role, seen in confirmed_swings(frame, scale)[0] if at < k < seen <= last}
        for scale in SCALES[-2:]
    ]
    common = {coord: max(coarse[coord], comparison[coord]) for coord in coarse.keys() & comparison.keys()}
    ordered = sorted(common)
    for first, middle, second in reversed(list(zip(ordered, ordered[1:], ordered[2:]))):
        if (first[1], middle[1], second[1]) != (forward, opposing, forward):
            continue
        first_index, middle_index, second_index = first[0], middle[0], second[0]
        if min(sign * bars[k]['Close'] for k in (first_index, second_index)) <= outer:
            continue
        if not opened <= sign * bars[middle_index]['Close'] <= closed:
            continue
        # A wick into the original body, or one isolated close there, is
        # insufficient to separate two movements from the same excursion.
        returned = [k for k in range(first_index + 1, second_index)
                    if opened <= sign * bars[k]['Close'] <= closed]
        if not any(right == left + 1 for left, right in zip(returned, returned[1:])):
            continue
        return {'earlier_attempt_k': at + 1, 'outer_price': sign * outer,
                'excursion_k': [first_index + 1, second_index + 1],
                'return_pivot_k': middle_index + 1, 'return_closes_k': [k + 1 for k in returned],
                'known_k': [common[turn] + 1 for turn in (first, middle, second)],
                'cutoff_k': last + 1}
    return None
