"""Test automatic relocation to one confirmed return after a body breakout."""
from collections import Counter
from pathlib import Path
import runpy
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
FROZEN = ROOT / 'SF67-229逐例总验收.json'


def choose(bars, main, band):
    i, side = main['bar'], main['direction']
    g = main['grades']
    if not band or not i or g['dl'] != 'S' or any(g[d] not in ('A', 'S', 'B') for d in ('pt', 'lk')):
        return None
    sign = 1 if side == 'long' else -1
    inner, outer = sorted(sign * x for x in band)
    first = bars[i]
    if not (sign * bars[i-1]['Close'] <= inner and sign * first['Open'] <= inner
            and sign * first['Close'] > outer):
        return None
    favorable = 'High' if sign == 1 else 'Low'
    # The first candle fully back inside the balance confirms an earlier
    # close back through the band. There is no special choice at chart end.
    for j in range(i+2, len(bars)):
        if sign * bars[j-1]['Close'] < inner and sign * bars[j][favorable] < inner:
            return j
    return None


def main():
    mode = sys.argv[1]
    assert mode in ('seal', 'check')
    _, _, state, scope, _, _ = runpy.run_path(str(ROOT/'完整父窗阶段验收.py'))['context']()
    baseline = scope.read(FROZEN)['rows']
    inputs = HERE / 'development-候选事件封存.json'
    sealed = HERE / '首破回落确认-训练时点封存.json'
    code = scope.sha(Path(__file__))
    inventory = scope.read(inputs)
    if mode == 'seal':
        choices = {}
        for row in state['read_rows']():
            if row['role'] != 'development':
                continue
            k = row['id']
            p = baseline[k]['final']
            r = inventory['observations'][k]
            assert scope.scope.digest(row['dataset']) == r['input_sha']
            candidate = choose(row['dataset']['bars'], p, r['band'])
            choices[k] = dict(primary=p['bar'], proposed=candidate)
        assert len(choices) == 181
        scope.save_once(sealed, dict(rule=code, input=scope.sha(inputs), choices=choices))
        print('181 unique decisions sealed',sum(x['proposed'] is not None for x in choices.values()),flush=True)
        return
    trace = scope.read(sealed)
    assert trace['rule'] == code and trace['input'] == scope.sha(inputs)
    counts, moves = Counter(), {}
    for row in state['read_rows']():
        if row['role'] != 'development':
            continue
        key = row['id']
        rule = trace['choices'][key]
        q = baseline[key]
        proposed = rule['proposed']
        if proposed is None:
            continue
        ref = next((x for x in row['reference']['cells'] if x['dim']=='sf'), None)
        hit = bool(ref and (proposed,q['final']['direction'])==(ref['at'],ref['side']))
        old_hit = q['final_matches']['per_dimension'].get('sf')
        counts.update(moved=1, scorable=int(ref is not None), aligned_point=int(hit), lost_existing=int(bool(old_hit)))
        moves[key] = dict(symbol=q['symbol'], before=rule['primary']+1, after=proposed+1,
                          target=ref['at']+1 if ref else None, old_hit=old_hit, clock_hit=hit)
        print(moves[key],flush=True)
    scope.save_once(HERE/'首破回落确认-训练逐例判定.json',
                   dict(predictions=scope.sha(sealed),counts=counts,rows=moves))
    print(dict(counts),flush=True)


if __name__ == '__main__':
    main()
