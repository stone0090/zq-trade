"""Measure body/wick test ranges and expose both the inner and outer crossing."""
from dataclasses import dataclass

import numpy as np

from 已完成摆动归属 import path


@dataclass(frozen=True)
class Boundary:
    first_test: int
    second_test: int
    inner: float
    outer: float
    kind: str
    return_inside: int | None


def observations(bars, at, side):
    """Use only completed pre-trigger swings to propose tested price ranges."""
    sign = 1 if side == 'long' else -1
    h = np.asarray([sign * b['High' if sign == 1 else 'Low'] for b in bars])
    o = np.asarray([sign * b['Open'] for b in bars])
    c = np.asarray([sign * b['Close'] for b in bars])
    if at < 32 or c[at] <= c[at-1]:
        return []
    body_high = np.maximum(o, c)
    result = {}
    for deviation in (1., 2.):
        _, turns = path(bars, side, at-1, deviation)
        tests = []
        for i, (_, confirmation, direction, _) in enumerate(turns):
            if direction != 1:
                continue
            left = turns[i-1][0]+1 if i else 0
            claim = left+int(np.argmax(h[left:confirmation+1]))
            if claim < at-90:
                continue
            tests.append((claim, float(np.max(body_high[left:confirmation+1])), float(h[claim])))
        for j, (second, inner_right, outer_right) in enumerate(tests):
            for first, inner_left, outer_left in tests[:j]:
                # Both visits traded into the same body-to-wick price range.
                if max(inner_left, inner_right) > min(outer_left, outer_right):
                    continue
                inner = max(inner_left, inner_right)
                outer = max(outer_left, outer_right)
                # Record which edge is first crossed here. A fresh crossing
                # needs an earlier return below that edge after the last test.
                for quote, level in ((inner, 'body'), (outer, 'wick')):
                    if not c[at-1] <= quote < c[at]:
                        continue
                    if np.any(c[second+1:at] > quote):
                        continue
                    later = np.flatnonzero(c[at+1:] < inner)
                    kind = 'gap_'+level if o[at] > quote else 'close_'+level
                    event = Boundary(first, second, inner*sign, outer*sign, kind,
                                     int(at+1+later[0]) if len(later) else None)
                    result[first, second, inner, outer, kind] = event
    return list(result.values())
