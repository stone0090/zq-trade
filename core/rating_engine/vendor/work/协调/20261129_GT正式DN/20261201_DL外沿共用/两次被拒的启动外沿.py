"""Check whether a later launch is still clearing the boundary of an older adjustment."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import sys

import numpy as np

HERE=Path(__file__).resolve().parent
for x in ('20261201_DL成交中心归属','20261201_DL往返归属'):
    sys.path.insert(0,str(HERE.parent/x))
from 成交中心的留存 import CLOCK, sources, resolve, read
from 往返证据 import confirmed_turns


def sources_with_fixed_reference():
    yield from sources()
    chart={x['prefix']['sha256']:x['prefix']['dataset'] for x in read(CLOCK/'末根轻越界裸图输入.json')}
    own=[dict(chart=chart[r['id']],role='fixed-entry-only',id=r['id'],truth=r['truth'],
              entry=tuple(r['reference']), prior=r['fixed_rate'])
         for r in read(CLOCK/'短端固定入口档位对照.json') if r['truth']=='S' and not r['same_entry']]
    if own:
        with ProcessPoolExecutor(min(3,len(own))) as pool:
            yield from pool.map(resolve,own)


def facts(bars,end,at,side):
    q=end-89
    if q<22 or not (end<at<=min(end+6,len(bars)-1)) or side not in ('long','short'):
        return {}
    left=q-17
    o,h,l,c=np.asarray([[v[k] for k in ('Open','High','Low','Close')]
                        for v in bars[left:at+1]],dtype=float).T
    u=float(np.median((h-l)[end-left-89:end-left+1]))
    if u<=0:
        return {}
    sign=1 if side=='long' else -1
    p=sign*(o+c)/2
    z=sign*c
    hi=h if sign==1 else -l
    lo=l if sign==1 else -h
    qt=q-left
    e=end-left
    stop=at-left
    turns=confirmed_turns(p[:e+1],1.5*u)
    highs=[k for k,_,v in turns if v==1 and qt-1<=k<e-2]
    lower=[k for k,_,v in turns if v==-1 and qt-3<=k<=e-2]
    result={}
    for first in highs:
        for second in highs:
            if second-first<16 or second<qt+30 or first>qt+45:
                continue
            bands=(p[first],p[second])
            if abs(bands[0]-bands[1])>.75*u:
                continue
            first_edge=float(np.max(hi[first-1:first+2]))
            second_edge=float(np.max(hi[second-1:second+2]))
            rail=max(first_edge,second_edge)
            if abs(first_edge-second_edge)>1.25*u or not z[stop]>rail:
                continue
            if max(z[first:stop])>rail+.10*u:
                continue
            if min(p[first:second+1])>=min(bands)-2*u or min(p[second:e+1])>=min(bands)-1.75*u:
                continue
            # The late launch must still clear the named quote, rather
            # than simply be an unrelated big candle within a different box.
            if z[stop]-rail>2*u:
                continue
            proof=dict(q=q,at=at,end=end,side=side,unit=u,
                       failed_attempts=[int(first+left),int(second+left)],
                       rail=sign*rail,launch=float(c[-1]),clear_margin=float(z[-1]-rail))
            result.setdefault('unreleased_outer_level',proof)
            for a in lower:
                if a>qt+3 or p[qt]-p[a]>1.5*u or p[a]>min(bands)-2*u:
                    continue
                # Compare independent reactions at the earlier adverse rail.
                b=next((k for k in lower if k>a+17 and abs(p[k]-p[a])<=u),None)
                if b is None or min(p[a:e+1])<p[a]-1.75*u:
                    continue
                if min(z[a:e+1])<lo[a]-u:
                    continue
                result.setdefault('early_rail_retained',proof|dict(early_support=[int(a+left),int(b+left)],
                           low_quote=float(sign*p[a])))
    return result


def main():
    c=Counter()
    results=[]
    for r in sources_with_fixed_reference():
        group=r['role']
        c[group+'/n']+=1
        if r['prior']!='C':
            continue
        e=r['e']
        at,side,_=r['entry']
        arms=facts(r['chart']['bars'],e,at,side)
        if arms:
            change='unscored' if r['truth'] is None else 'gain' if r['truth']=='S' else 'loss'
            for arm in arms:
                c[f'{group}/{arm}/{change}']+=1
            results.append(dict(id=r['id'],symbol=r['chart']['symbol'],role=group,
                                expected=r['truth'],arms=arms))
    with (HERE/'启动外沿留存预检.json').open('x') as f:
        json.dump(dict(counts=c,rows=results),f,ensure_ascii=False,allow_nan=False,indent=2)
    print(dict(c))
    print([(r['symbol'],r['expected'],list(r['arms'])) for r in results])


if __name__=='__main__':
    main()
