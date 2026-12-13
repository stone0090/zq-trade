"""Check both old rails against actual occupation after the early defended reaction."""
from collections import Counter
import json

import numpy as np

from 旧支撑是否持续在场 import HERE, observe, sources_with_fixed_reference


def evidence(bars,end,side):
    proof=observe(bars,end,side).get('no_intervening_accepted_layer')
    if proof is None:
        return {}
    u=proof['unit']
    s=1 if side=='long' else -1
    floor=s*proof['rail']
    roof=s*proof['old_reaction']
    v=s*np.asarray([[r['Open'],r['Close']] for r in bars[proof['first']:end+1]])
    pay=v.mean(axis=1)
    close=v[:,1]
    broken=(pay<floor-.5*u)&(close<floor-.5*u)
    no_adverse=not bool(np.any(broken[:-1]&broken[1:]))
    # The late consolidation must physically occupy the earlier parent.
    # When the pre-launch trading is already well beyond the opposite
    # rail, the latest entry corresponds to a different local range.
    terminal=(pay[-5:]<=roof+u/2)&(close[-5:]<=roof+u/2)
    terminal_inside=bool(np.count_nonzero(terminal)>=3 and terminal[-1])
    facts=proof|dict(closed_adverse_bars=int(broken.sum()),
                     terminal_inside=int(terminal.sum()),terminal_price=float(s*close[-1]))
    return dict(facts=facts,adverse_retained=no_adverse,terminal_attached=terminal_inside,
                both=no_adverse and terminal_inside)


def main():
    stats=Counter()
    rows=[]
    for r in sources_with_fixed_reference():
        role=r['role']
        stats[role+'/n']+=1
        if r['prior']!='C':
            continue
        out=evidence(r['chart']['bars'],r['e'],r['entry'][1])
        if not out:
            continue
        for arm in ('adverse_retained','terminal_attached','both'):
            if out[arm]:
                flag='unscored' if r['truth'] is None else 'gain' if r['truth']=='S' else 'loss'
                stats[f'{role}/{arm}/{flag}']+=1
        rows.append(dict(id=r['id'],symbol=r['chart']['symbol'],role=role,truth=r['truth'],**out))
    with (HERE/'两侧持续归属预检.json').open('x') as f:
        json.dump(dict(stats=stats,rows=rows),f,ensure_ascii=False,allow_nan=False,indent=2)
    print(dict(stats))
    print([(r['symbol'],r['truth'],r['adverse_retained'],r['terminal_attached']) for r in rows])


if __name__=='__main__':
    main()
