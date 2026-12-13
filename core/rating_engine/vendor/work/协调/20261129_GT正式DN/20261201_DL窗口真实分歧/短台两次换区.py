"""Test the earlier two-gap evidence against new equal-entry window disagreements."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from statistics import median

import numpy as np

from 分歧窗训练对照 import HERE, read, sources, arithmetic


def witness(bars,at,end,side,lefts):
    q=end-89
    if q<5 or at<=end or side not in ('long','short'):
        return {}
    main,near=(lefts.get(k) for k in ('selected_structure','balance_envelope_32'))
    if main is None or near is None or (main<=q)==(near<=q):
        return {}
    o,h,l,c=arithmetic(bars[:at+1],side).T
    unit=float(median((h-l)[end-31:end+1]))
    if unit<=0:
        return {}
    gaps=[k for k in range(end+1,at+1) if l[k]-h[k-1]>=unit]
    if not gaps:
        return {}
    launch=gaps[0]
    result={}
    for left in range(end,q,-1):
        old_lo=float(h[left])
        old_hi=float(l[left-1])
        if old_hi-old_lo<unit:
            continue
        # Between the two events, real prints never returned to the
        # departed prices. Preserve the distinction between an actual
        # new close beyond that floor and a return inside the old move.
        stay=old_hi-float(np.max(h[left:launch]))
        if stay<unit or np.min(l[launch:at+1])<=max(h[launch-1],old_lo):
            continue
        if at-left>=90 or c[at]>c[left-1]:
            continue
        touch=min(l[launch],old_hi)-max(h[launch-1],old_lo)
        setup=dict(a=left,b=launch,q=q,at=at,earlier_close=float(c[left-1]),
                   actual_close=float(c[at]),overlap=float(touch/unit),
                   latest_window=int(max(main,near)),age=end-left+1,
                   old_gap=[old_lo,old_hi],tail_gap=[float(h[launch-1]),float(l[launch])])
        result.setdefault('no_new_outer_close',setup)
        if touch>=unit:
            result.setdefault('confirmed_whole_gaps',setup)
        if touch>=unit and (o[launch]>c[left-1] or h[at]>c[left-1]):
            result.setdefault('whole_gaps_trade_probes_old_exit',setup)
    return result


def run():
    report=read(HERE/'同点训练及补证分歧.json')
    definitions={r['id']:r for r in report['rows']}
    seen=set()
    counts=Counter()
    found=[]
    for r in sources():
        k=r['id']
        if k not in definitions or k in seen:
            continue
        seen.add(k)
        d=definitions[k]
        proof=witness(r['chart']['bars'],d['at'],d['end'],d['side'],d['lefts'])
        if not proof:
            continue
        role=d['role']
        for arm in proof:
            counts[f'{role}/{arm}/'+('protected' if d['prior']=='C' and d['truth']=='C' else
                   ('gain' if d['truth']=='C' else 'loss') if d['prior']=='S' else 'unresolved')]+=1
        found.append(dict(symbol=d['symbol'],role=role,id=k,prior=d['prior'],truth=d['truth'],
                          entry=(d['at'],d['side']),proof=proof))
    receipt=dict(counts=dict(counts),cases=found,probe_count=len(definitions),
                 sha=sha256(Path(__file__).read_bytes()).hexdigest())
    with (HERE/'两次脱离单因素预检.json').open('x') as handle:
        json.dump(receipt,handle,indent=2,allow_nan=False)
    print(dict(counts),flush=True)
    for r in found:
        print(r['symbol'],r['role'],r['prior'],r['truth'],list(r['proof']),flush=True)


if __name__=='__main__':
    run()
