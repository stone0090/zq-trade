"""Recognize when a one-bar-old, unqualified attempt failed at a confirmed swing edge."""


def rejected_edge_probe(bars, point):
    from pandas import DataFrame

    from core.analyzer.structure_cycles import SCALES, confirmed_swings
    from core.types import AnalyzerConfig

    at = point['bar']
    if (at != len(bars) - 2 or point['grades']['dl'] != 'C'
            or point['group'] != '近两周没机会' or point['direction'] not in ('long', 'short')):
        return None

    sign = 1 if point['direction'] == 'long' else -1
    edge_kind, extreme = ('high', 'High') if sign == 1 else ('low', 'Low')
    attempt, latest = bars[at], bars[-1]
    if (sign * (attempt['Close'] - attempt['Open']) <= 0
            or sign * (latest['Close'] - latest['Open']) >= 0):
        return None

    # The resistance or support must have been recognizable before the probe.
    minimum = AnalyzerConfig().dl_min_klines
    for_boundary = DataFrame(bars[:at])
    levels = [
        {k: confirmed for k, kind, confirmed in confirmed_swings(for_boundary, scale)[0]
         if kind == edge_kind and max(0, at - minimum) <= k < confirmed < at}
        for scale in SCALES[-2:]
    ]
    candidates = []
    for pivot in set.intersection(*(set(level) for level in levels)):
        edge = sign * bars[pivot][extreme]
        # Neither a close through the older edge nor continued trade at the
        # edge supports replacing the old entry on this evidence alone.
        if (sign * attempt[extreme] <= edge or sign * attempt['Close'] >= edge
                or sign * latest[extreme] >= edge):
            continue
        confirmed = max(level[pivot] for level in levels)
        if any(sign * row['Close'] >= edge for row in bars[confirmed:at]):
            continue
        candidates.append((edge, pivot, confirmed))
    if not candidates:
        return None
    edge, pivot, confirmed = max(candidates)
    return {'swing_k': pivot + 1, 'swing_known_k': confirmed + 1, 'old_probe_k': at + 1,
            'cutoff_k': at + 2, 'swing_price': sign * edge,
            'probe_extreme': attempt[extreme], 'probe_close': attempt['Close'],
            'current_extreme': latest[extreme], 'current_close': latest['Close']}
