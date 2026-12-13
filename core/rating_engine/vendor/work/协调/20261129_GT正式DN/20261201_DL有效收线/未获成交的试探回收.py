"""Check an unaccepted attempt and its first real close beyond the failed bar."""
from collections import Counter
import json

import numpy as np

from 收线的结构归属 import HERE,read,roster


def observe(bars,at,old_side):
    end=len(bars)-1
    if end<32 or at is None or at>=end-2 or old_side not in ('long','short'):
        return {}
    offset=end-31
    o,h,l,c=np.array([[v[k] for k in ('Open','High','Low','Close')]
                      for v in bars[offset:end+1]],dtype=float).T
    if c[-1]==o[-1]:
        return {}
    side='long' if c[-1]>o[-1] else 'short'
    sign=1 if side=='long' else -1
    hi=sign*(h if sign==1 else l)
    lo=sign*(l if sign==1 else h)
    o=o*sign
    c=c*sign
    unit=float(np.median((h-l)[:-1]))
    if unit<=0 or c[-1]-o[-1]<unit/2:
        return {}
    evidence={}
    for k in range(len(c)-7,len(c)-2):
        rail=float(np.max(hi[k-6:k]))
        if c[k]>rail or hi[k]<rail+unit/4:
            continue
        if any(c[k+1:-1]>hi[k]) or c[-1]<=max(hi[k:-1]):
            continue
        # It has to have returned to prior transaction prices after the
        # failed test. A continuation over several small candles is separate.
        traded_inside=bool(min((o[k+1:-1]+c[k+1:-1])/2)<=rail)
        anchored_open=bool(o[k+1]<=rail)
        p=dict(at=end,side=side,failed_at=k+offset,active_rail=sign*rail,
               failed_extreme=sign*float(hi[k]),unit=unit,
               last_max=sign*float(max(hi[k:-1])),close=sign*float(c[-1]))
        if traded_inside:
            evidence.setdefault('ever_poked',p)
        if o[k]>rail+unit/4 and c[k]<=o[k]-unit/2 and (traded_inside or anchored_open):
            evidence.setdefault('opened_beyond_and_failed',p|dict(
                failed_open=sign*float(o[k]), next_open=sign*float(o[k+1]),
                returned_by_completed_body=traded_inside))
    return evidence


def sources():
    yield from roster()
    inputs={r['symbol']:r for r in read(HERE/'末根轻越界裸图输入.json')}
    raw=HERE/'末根轻越界原行情冷算.json'
    if raw.exists():
        for r in read(raw)['result']:
            c=inputs[r['symbol']]
            at,side,grade=r['reference']
            yield dict(role='first-outside-source',id=c['prefix']['sha256'],
                       chart=c['prefix']['dataset'],previous=r['prior'],
                       refs=tuple((t-1,side,None,grade) for t in at))


def main():
    counts=Counter()
    studies=[]
    for r in sources():
        role=r['role']
        counts[role+'/n']+=1
        p=r['previous']
        proposed=observe(r['chart']['bars'],p['bar'],p['direction'])
        if not proposed:
            continue
        prior=(p['bar'],p['direction'])
        refs=[tuple(t[:2]) for t in r['refs']]
        status={}
        for k,e in proposed.items():
            new=(e['at'],e['side'])
            status[k]=status_key='gain' if new in refs and prior not in refs else (
                          'loss' if prior in refs and new not in refs else 'unchanged')
            if len(refs)>1:
                status[k]=status_key='ambiguous-reference'
            counts[f'{role}/{k}/{status_key}']+=1
        studies.append(dict(id=r['id'],symbol=r['chart']['symbol'],role=role,
                            events=proposed,before=prior,refs=refs,status=status))
    name='试探回收全补证预检.json' if (HERE/'末根轻越界原行情冷算.json').exists() else '试探回收-连续开盘预检.json'
    with (HERE/name).open('x') as f:
        json.dump(dict(counts=counts,studies=studies),f,ensure_ascii=False,allow_nan=False,indent=2)
    print(dict(counts))
    print([(r['symbol'],r['status']) for r in studies],flush=True)


if __name__=='__main__':
    main()
