"""Market-only evidence for a failed terminal return after relocation."""


from math import ceil, sqrt

import numpy as np


def gap_residence(bars, window, side):
    start, stop = window
    values = bars[start:stop+1]
    if len(values) < 16:
        return dict(status="short_parent")
    unit = float(np.median([b["High"] - b["Low"] for b in values]))
    if unit <= 0:
        return dict(status="zero_price_unit")
    span = ceil(sqrt(len(values)))
    o, c, high, low = np.asarray([(q["Open"],q["Close"],q["High"],q["Low"]) for q in values]).T
    observation = []
    for i in range(span, len(values)-span+1):
        gap_up = low[i] - high[i-1]
        gap_down = low[i-1] - high[i]
        gap = max(gap_up, gap_down)
        if gap < unit:
            continue
        going_up = gap_up > gap_down
        # Orient to the direction of the actual discontinuity. A whole body
        # beyond the edge counts as observed residence. Transit within the
        # untraded interval supplies evidence neither for nor against.
        direction = 1 if going_up else -1
        earlier_edge = direction * (high[i-1] if going_up else low[i-1])
        arriving_edge = direction * (low[i] if going_up else high[i])
        body = (direction*np.column_stack((o,c)))
        old = body.max(axis=1) <= earlier_edge
        new = body.min(axis=1) >= arriving_edge
        old_prefix = int(np.count_nonzero(old[:i]))
        new_prefix = int(np.count_nonzero(new[:i]))
        after_new = int(np.count_nonzero(new[i:]))
        after_old = int(np.count_nonzero(old[i:]))
        tail_new = int(np.count_nonzero(new[-span:]))
        # This check allows a real revisit after the gap. It asks where
        # bodies persist before, after, and at the same frozen endpoint.
        sustained = old_prefix*2 > i and after_new*2 > len(values)-i and tail_new*2 > span
        observation.append(dict(at=start+i, gap_units=float(gap/unit), before_bars=i, after_bars=len(values)-i,
                                before_old=old_prefix,before_new=new_prefix,after_old=after_old,after_new=after_new,
                                terminal_bars=span,terminal_new=tail_new,sustained=sustained,
                                relative_move="favorable" if (side=="long")==going_up else "adverse",
                                old_edge=float(direction*earlier_edge),new_edge=float(direction*arriving_edge)))
    return dict(status="measured",window=window,gaps=observation)


def relocation_hypotheses(evidence):
    cases = []
    for gap in evidence.get("gaps", []):
        local = ceil(gap["terminal_bars"]/2)
        if min(gap["before_old"],gap["before_new"]) < local:
            continue
        if 2*gap["after_new"] <= gap["after_bars"] or 2*gap["terminal_new"] <= gap["terminal_bars"]:
            continue
        if gap["after_old"] >= local:
            continue
        cases.append(gap)
    return cases


def failed_reentry(bars, span, gap):
    right = span[1]
    tail_start = right-gap["terminal_bars"]+1
    edge = gap["new_edge"]
    direction = 1 if edge>gap["old_edge"] else -1

    def state(bar):
        opened,closed = direction*bar["Open"],direction*bar["Close"]
        if min(opened,closed)>=direction*edge:
            return "new_side"
        if max(opened,closed)<direction*edge:
            return "old_direction"
        return "crossing_edge"

    tail = [state(b) for b in bars[tail_start:right+1]]
    # The return must leave the new side in actual quoted body prices,
    # then fail to stay there and finish back on the new side.
    try:
        first_new = tail.index("new_side")
    except ValueError:
        return None
    if tail[-1]!="new_side" or "old_direction" not in tail[first_new+1:]:
        return None
    reversal = max(i for i,v in enumerate(tail) if v=="old_direction")
    return dict(last_reentry=tail_start+reversal, last=right, trace=tail)


def evidence(bars, span, side, votes):
    if not span:
        return dict(reason="no_native_parent", relocation=[], reentry=[], proposed=False)
    measured = gap_residence(bars, span, side)
    relocations = relocation_hypotheses(measured)
    retests = [{**gap, **proof} for gap in relocations
               if (proof := failed_reentry(bars, span, gap))]
    # Two incompatible grades cannot corroborate either grade. Retain the
    # original contour on one positive vote or agreement across both votes.
    positive = {votes[k] for k in ("shape", "facts") if votes[k] in ("A", "B")}
    return dict(reason=measured["status"], relocation=relocations, reentry=retests, votes=votes,
                proposed=bool(retests and len(positive) != 1))
