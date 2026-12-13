"""Compare clearance of actual retest prices with clearance of their band midpoint."""
from collections import Counter
from pathlib import Path
import runpy

HERE = Path(__file__).resolve().parent
probe = runpy.run_path(str(HERE / '开发事实.py'))
scope, guard, BASE, state = (probe[k] for k in ('scope', 'guard', 'BASE', 'state'))


def evidence(data, p, prior):
    at, side, _ = guard['point'](p)
    signed = probe['normalize'](data['bars'][:at + 1], side)
    sign = 1 if side == 'long' else -1
    lo, hi = sorted(sign * q for q in prior['band'])
    level_at = {i: signed[i]['High'] for i in prior['events']}
    strongest = max(level_at.values())
    touched = [i for i in range(prior['launch'], at + 1)
               if signed[i]['Low'] <= strongest <= signed[i]['High']]
    open_gap = [i for i in range(prior['launch'], at + 1)
                if signed[i - 1]['High'] < strongest < signed[i]['Low']]
    cleared_narrow = prior['traded'] is not None
    flags = {
        'widest_trial_only_cleared_by_gap': cleared_narrow and bool(open_gap) and not touched
                                            and signed[at]['Close'] > strongest,
        'wick_passes_strongest_trial_but_settlement_does_not': cleared_narrow and strongest > hi
                    and hi < signed[at]['Close'] < strongest <= max(signed[k]['High'] for k in touched)
                    if touched else False,
    }
    return dict(trial_extremes={i: q * sign for i, q in level_at.items()},
                strongest=strongest * sign, terminal=signed[at]['Close'] * sign,
                band=[lo * sign, hi * sign], touched=touched, gap=open_gap, flags=flags)


def run():
    priors = scope.read(HERE / '开发分档实体共价.json')
    assert priors['base'] == scope.sha(BASE) and priors['script'] == scope.sha(HERE / '开发事实.py')
    counters = Counter()
    measured = {}
    for row, p, _ in state['rows']('development'):
        m, i = row['dataset'], row['id']
        prior = priors['facts'].get(i)
        if prior is None or prior['result'] is None:
            continue
        assert prior['market'] == scope.scope.digest(m)
        result = evidence(m, p, prior['result'])
        measured[i] = dict(**result, symbol=m['symbol'], ref=prior['reference'], mode=prior['mode'])
        for kind, flag in result['flags'].items():
            if flag:
                counters[kind + '/' + str(prior['reference'])] += 1
                print(m['symbol'], prior['reference'], kind, result, flush=True)
    scope.save_once(HERE / '开发实际越过试价极值.json', dict(base=scope.sha(BASE),
                    source=scope.sha(Path(__file__)), prior=scope.sha(HERE / '开发分档实体共价.json'),
                    scope=scope.sha(scope.ACTIVE), counts=dict(counters), cases=measured))
    print(dict(counters),flush=True)


if __name__=='__main__':
    run()

