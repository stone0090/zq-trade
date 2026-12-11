"""Same-band GT retests with causal opening-price confirmation."""

from math import isclose

import numpy as np
from pandas import DataFrame, DatetimeIndex

from core.analyzer.platform import analyze_platform
from core.analyzer.structure import measure_explicit_structure
from core.analyzer.structure_cycles import SCALES, confirmed_swings
from core.teacher_v3_momentum import active_phase, contact_roles
from core.teacher_v3_platform import group_retests as sealed_group_retests
from core.teacher_v3_release import confirmation_clock
from core.types import AnalyzerConfig
from core.utils.helpers import calc_atr, price_clustering


def retest_opening_evidence(bars, first_touch, turn, band, direction, atr):
    """Prove that the open had already confirmed the turn before reaching the band."""
    sign = 1 if direction == 'long' else -1
    opening = bars[first_touch]['Open']
    threshold = bars[turn]['Close'] + sign * max(SCALES) * atr
    delta = sign * (opening - threshold)
    before_touch = sign * opening < min(sign * price for price in band)
    return {'opening': opening, 'threshold': threshold, 'full_bar_atr': atr,
            'opened_before_touch': before_touch,
            'confirmed_at_open': before_touch and (delta >= 0 or isclose(delta, 0, abs_tol=1e-10))}


def group_retests(bars, contacts, end, direction, *, band=None):
    """Separate two contact runs only when their intervening turn was confirmed."""
    if not contacts:
        return [], []
    if band is None:
        return sealed_group_retests(bars, contacts, end, direction)
    side = 'low' if direction == 'long' else 'high'
    frame = DataFrame(bars[:end + 1])
    swings = [confirmed_swings(frame, scale) for scale in SCALES]
    groups, witnesses = [[contacts[0]]], []
    for left, right in zip(contacts, contacts[1:]):
        before = [
            {bar: confirmed for bar, role, confirmed in options
             if role == side and left[1] < bar <= confirmed < right[0]}
            for options, _ in swings
        ]
        shared = set.intersection(*(set(options) for options in before))
        turn = max(shared, default=None)
        proof = None
        options = before
        if turn is None:
            first_touch = right[0]
            options = [{bar: confirmed for bar, role, confirmed in swings_at_scale
                        if role == side and left[1] < bar < first_touch and bar <= confirmed <= first_touch}
                       for swings_at_scale, _ in swings]
            shared = set.intersection(*(set(group) for group in options))
            # The full bar's ATR is an upper bound on the ATR at its first print.
            atr = float(swings[0][1][first_touch])
            for candidate in sorted(shared, reverse=True):
                evidence = retest_opening_evidence(bars, first_touch, candidate, band, direction, atr)
                if evidence['confirmed_at_open']:
                    turn, proof = candidate, evidence
                    break
        if turn is None:
            if any(before):
                return None, []
            groups[-1].append(right)
            continue
        witness = {'turn': turn, 'confirmed_by_scale': {
            str(scale): events[turn] for scale, events in zip(SCALES, options)}}
        if proof is not None:
            witness['opening_evidence'] = proof
        witnesses.append(witness)
        groups.append([right])
    return groups, witnesses


def band_candidates(bars, start, end, direction, market):
    """Enumerate both padding choices for the existing price clusters on one interval."""
    frame = DataFrame(bars[:end + 1])
    frame.index = DatetimeIndex(frame['time'])
    window = frame.iloc[start:end + 1]
    config = AnalyzerConfig()
    parent = measure_explicit_structure(frame, start, end, config)
    role, field, percentile, entry_side = (
        ('resistance', 'High', 70, 'bullish') if direction == 'long'
        else ('support', 'Low', 30, 'bearish'))
    values = window[field].to_numpy(dtype=float)
    threshold = np.percentile(values, percentile)
    extreme = values[values >= threshold] if direction == 'long' else values[values <= threshold]
    width = calc_atr(window).mean() * config.pt_bin_width_atr_ratio
    if not np.isfinite(width) or width <= 0:
        width = 0.01
    for center, frequency in price_clustering(extreme, width, top_n=5):
        for wider in (False, True):
            measured = analyze_platform(
                frame, parent, config, market=market, entry_direction=entry_side,
                candidate_levels={role: (center, frequency)}, boundary_search=wider)
            low, high = (float(getattr(measured, f'{role}_zone_{edge}')) for edge in ('low', 'high'))
            if 0 < low <= high:
                yield (low, high), {'source': 'boundary_search' if wider else 'platform',
                                    'center': float(center), 'frequency': int(frequency)}


def waiting_platform_replacement(bars, at, direction, market, mark):
    """Find confirmation of an earlier trial before the two original waiting-platform rounds."""
    start, end, low, high = mark
    if not 0 <= start < end < at < len(bars) or end - start + 1 < AnalyzerConfig().dl_min_klines:
        return None

    def rounds(band):
        if any(row['phase'] != 'inside' for row in confirmation_clock(bars, band, [end + 1, at], direction)['bars']):
            return None, []
        reset, visits = active_phase(contact_roles(bars, band, start, end, direction))
        if reset:
            return None, []
        return group_retests(bars, [row['span'] for row in visits], end, direction, band=band)

    original, _ = rounds((low, high))
    if original is None or len(original) != 2:
        return None

    def shares_touch(one, other):
        return any(max(a, c) <= min(b, d) for a, b in one for c, d in other)

    compatible = {}
    for band, source in band_candidates(bars, start, end, direction, market):
        groups, evidence = rounds(band)
        if (groups is None or len(groups) != 3 or groups[0][-1][1] >= original[0][0][0]
                or not all(shares_touch(old, new) for old, new in zip(original, groups[1:]))):
            continue
        identity = (source['center'], tuple(tuple(tuple(span) for span in group) for group in groups))
        compatible.setdefault(identity, {})[source['source']] = (band, groups, evidence)

    supported = [(variants['platform'], variants['boundary_search'][0], center)
                 for (center, _), variants in compatible.items()
                 if set(variants) == {'platform', 'boundary_search'}
                 and max(low, variants['boundary_search'][0][0]) <= min(high, variants['boundary_search'][0][1])]
    if len(supported) != 1:
        return None
    (band, groups, evidence), corroborating, center = supported[0]
    return {'span': [start, end], 'original_band': [low, high], 'band': list(band),
            'comparison_band': list(corroborating), 'center': center,
            'original_rounds': original, 'rounds': groups, 'separators': evidence}
