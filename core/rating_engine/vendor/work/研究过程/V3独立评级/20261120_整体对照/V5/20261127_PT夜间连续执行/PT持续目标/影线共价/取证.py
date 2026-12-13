"""Nominate a common rejection quote without filtering highs by their dispersion."""
from collections import Counter
from pathlib import Path
from statistics import median
import runpy
import sys

HERE = Path(__file__).resolve().parent
TARGET = HERE.parent
PREVIOUS = TARGET / '窗口主动回溯/在场试价.py'
BASE = TARGET / '研究库完整增量-window-return.json'
earlier = runpy.run_path(str(PREVIOUS))
scope, guard = earlier['scope'], earlier['guard']
history, windows = earlier['study'], earlier['early']
normalize = windows['normalize']
measure = windows['edges']['measure']
current = windows['edges']['current']


def rows(role):
    old_stage = scope.read(TARGET / '窗口主动回溯' / (role + '回溯整链.json'))
    assert old_stage['seal'] == scope.read(TARGET / '窗口主动回溯/实际回溯封存.json')
    assert scope.sha(TARGET / '窗口主动回溯' / (role + '回溯整链.json')) == scope.read(BASE)['proof_files'][role]
    changes = old_stage['changed']
    for row, old, reading, full in history['scan'](role):
        if row['id'] in changes:
            yield row, changes[row['id']], None, None
        else:
            yield row, old, reading, full


def printed_prices(candles, support):
    # A real quote has to come from an observed transaction boundary.
    return sorted({v for b in candles for v in (b['High'], max(b['Open'],b['Close'])) if v >= support})


def offers(candles, start, cut, unit, quotes):
    for price in quotes:
        result = measure(candles, (price, price), unit)
        complete = current(result)
        triplet = (complete[-3:] if start == cut and len(complete) >= 3 else
                  earlier['triad'](complete, start, cut) if start < cut else None)
        if not triplet:
            continue
        rebound = min((candles[e['peak']]['High'] - candles[e['away']]['Close']) / unit for e in triplet)
        if rebound <= 0:
            continue
        highs = [candles[e['peak']]['High'] for e in triplet]
        # This arm covers where the wick-disparity filter excluded the
        # common quote. When that filter would allow the three highs, the
        # existing quote pool continues to own the case.
        eps = max(unit * 1e-8, 1e-12)
        if max(highs) - price <= unit + eps:
            continue
        yield price, triplet, rebound, highs


def nomination(market, p, reading, model, arm):
    at, side = p['bar'], p['direction']
    a, z = reading['prelaunch']
    ctx = windows['Context'].freeze(market, at, side)
    assert windows['digest'](ctx.dataset) == p['entry_sha']
    raw = ctx.dataset['bars']
    series = normalize(raw[:z+1], side)
    sign = 1 if side == 'long' else -1
    old_center = sign*sum(reading['band'])/2
    unit = median(x['High']-x['Low'] for x in series[max(a,z-63):z+1])
    if unit <= 0:
        return None
    quarter = sorted(b['Close'] for b in series[a:])[3*(z-a+1)//4]
    if arm == 'current':
        starts = [a]
    else:
        coords = windows['candidate_windows'](ctx, [a,z])
        starts = []
        for start, end in coords:
            assert end == z
            phase = windows['facts'](raw, start, a, z)
            if windows['closed_before_boundary'](phase) and windows['compare'](model, {'evidence':phase}) is True:
                starts.append(start)
    if not starts:
        return None
    broad = series[min(starts):]
    all_quotes = printed_prices(broad, quarter)
    # Every candidate is checked afresh under the selected causal start.
    for start in sorted(starts, reverse=True):
        candles = series[start:]
        printed = printed_prices(candles, quarter)
        assert set(printed)<=set(all_quotes)
        possibilities = []
        for quote, times, depth, extremes in offers(candles, start, a, unit, printed):
            if start<a and len(current(measure(series[a:], (quote, quote), unit)))>=3:
                # Retain a single explanation for each candidate.
                continue
            possibilities.append(dict(band=[sign*quote,sign*quote],events=times,
                                      weakest_retreat=depth,span=[start,z],extremes=extremes))
        if possibilities:
            return min(possibilities,key=lambda x: (abs(sign*x['band'][0]-old_center),
                    -x['events'][-1]['away'],-x['weakest_retreat'],x['band'][0]*sign))
    return None


def run():
    lock = scope.read(windows['PAIR_LOCK'])
    counts, nominations, remarks = Counter(), {}, {}
    for row,p,reading,full in rows('development'):
        if not reading or p['grades']['pt']!='B' or full:
            continue
        data = row['dataset']
        truth = next((c['reference'] for c in row['reference']['cells']
                    if c['dim']=='pt' and guard['point'](p)==(c['at'],c['side'],c['input_sha'])),None)
        count_key='eligible/'+str(truth)
        counts[count_key]+=1
        group='|'.join((data['market'],data['symbol'].upper(),row['cluster']))
        model=lock['groups'][group]
        answers={arm:nomination(data,p,reading,model,arm) for arm in ('current','earlier')}
        for arm, answer in answers.items():
            if answer is not None:
                counts['proposal/'+arm+'/'+str(truth)]+=1
        result=answers['current'] or answers['earlier']
        if result:
            ident=row['id']
            nominations[ident]=answers
            remarks[ident]=dict(symbol=data['symbol'],target=truth,point=list(guard['point'](p)))
            print(data['symbol'],truth,{k:(v['band'],v['span']) for k,v in answers.items() if v},flush=True)
    scope.save_once(HERE/'开发影线共价.json',dict(scope=scope.sha(scope.ACTIVE),code=scope.sha(Path(__file__)),
        previous=scope.sha(BASE), policy=scope.sha(windows['PAIR_LOCK']),
        role='development',count=dict(counts),market_nominations=nominations,for_scoring=remarks))
    print(dict(counts),flush=True)


if __name__=='__main__':
    run()
