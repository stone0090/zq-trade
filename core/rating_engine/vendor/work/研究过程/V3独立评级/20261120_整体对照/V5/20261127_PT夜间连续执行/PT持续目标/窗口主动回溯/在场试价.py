"""Measure market-generated earlier PT windows and same-segment controls at the fixed entry."""
from collections import Counter
from pathlib import Path
import runpy

HERE = Path(__file__).resolve().parent
TARGET = HERE.parent
NIGHT = TARGET.parent
SCAN = TARGET / '同带完整试价/开发取证.py'
CANDIDATES = TARGET / '早段端点归属/早窗取证.py'
study = runpy.run_path(str(SCAN))
early = runpy.run_path(str(CANDIDATES))
scope, guard = study['scope'], study['guard']


def triad(events, start, cut):
    """Earlier visit must have closed its departure before the incumbent start."""
    if len(events) < 3:
        return None
    early = [k for k, e in enumerate(events) if start + e['away'] < cut]
    late = [k for k, e in enumerate(events) if start + e['first'] >= cut]
    if not early or not late:
        return None
    # Keep the most recent fully evidenced visits, preserving at least one
    # completed old visit and one independent current visit.
    last = set(range(max(0, len(events) - 3), len(events)))
    if not last.intersection(early):
        last.remove(min(last))
        last.add(early[-1])
    if not last.intersection(late):
        return None
    return [events[k] for k in sorted(last)]


def choices(market, old, read, models):
    at, side = old['bar'], old['direction']
    context = early['Context'].freeze(market, at, side)
    assert early['digest'](context.dataset) == old['entry_sha']
    candles = context.dataset['bars']
    first, end = read['prelaunch']
    family = '|'.join((market['market'], market['symbol'].upper()))
    candidates = early['candidate_windows'](context, [first, end])
    proposals = []
    counts = Counter()
    for start, stop in candidates:
        counts['proposed_starts'] += 1
        assert start < first <= stop == end
        phase = early['facts'](candles, start, first, end)
        if not phase:
            continue
        closed = early['closed_before_boundary'](phase)
        is_same = early['compare'](models, {'evidence': phase}) is True
        counts['old_range_proof'] += closed and is_same
        # Existing broad range classifier and actual PT candidate are kept
        # separate here to quantify the effect of requiring the range proof.
        w = candles[start:end + 1]
        out = early['precise_events'](w, side, read['band'])
        found = triad(out, start, first)
        if found:
            proposals.append(dict(span=[start,end], band=read['band'], origin='same_price',
                                  events=found, phase=phase, closed=closed, is_same=is_same))
        _, _, prices = early['edges']['market_pool'](w, side)
        for alternative in prices:
            band = alternative['band']
            if band == read['band']:
                continue
            tested = early['precise_events'](w, side, band)
            extra = triad(tested, start, first)
            if not extra:
                continue
            current = early['precise_events'](candles[first:end + 1], side, band)
            if len(current) >= 3:
                # Its improvement does not need any earlier observations.
                continue
            proposals.append(dict(span=[start,end], band=band, origin='from_completed_trials',
                                  events=extra, phase=phase, closed=closed, is_same=is_same))
    return proposals, counts, family


def run():
    rule = scope.read(early['PAIR_LOCK'])
    assert rule['scope'] == scope.sha(scope.ACTIVE)
    activity = Counter()
    items = {}
    for row, old, reading, full in study['scan']('development'):
        if not reading or old['grades']['pt'] != 'B' or full:
            continue
        market = row['dataset']
        key = '|'.join((market['market'], market['symbol'].upper(), row['cluster']))
        found, counts, _ = choices(market, old, reading, rule['groups'][key])
        p = guard['record'](row['reference'],old)
        rec = next((c for c in row['reference']['cells'] if c['dim']=='pt'), None)
        correct = rec['reference'] if rec and p['prefix']['dl'] and guard['point'](old) == (
            rec['at'], rec['side'], rec['input_sha']) else None
        admitted = [r for r in found if r['closed'] and r['is_same']]
        activity.update(eligible=1, has_earlier_window=bool(counts['proposed_starts']),
                        has_market_trials=bool(found), has_approved_range_proof=bool(admitted))
        activity['target/' + str(correct)] += 1
        activity['proposals/' + str(correct)] += bool(found)
        activity['proposals_with_range_proof/' + str(correct)] += bool(admitted)
        if found or correct=='A':
            items[row['id']] = dict(symbol=market['symbol'], before=old['grades']['pt'], target=correct,
                point=list(guard['point'](old)), measured=counts, offers=found, admitted=len(admitted))
        if found or correct=='A':
            print(market['symbol'], correct, len(found), len(admitted),
                  {tuple(f['span']) for f in found}, flush=True)
    scope.save_once(HERE/'开发回溯取证.json', dict(code=scope.sha(Path(__file__)), role='development',
        scope=scope.sha(scope.ACTIVE), count=dict(activity), range_policy=scope.sha(early['PAIR_LOCK']),
        data=items))
    print(dict(activity), flush=True)


if __name__ == '__main__':
    run()
