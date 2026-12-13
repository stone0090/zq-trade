"""Locate the same defended rail at multiple times in the terminal adjustment."""
from collections import Counter
import json

import numpy as np

from 两次被拒的启动外沿 import HERE, sources_with_fixed_reference, confirmed_turns


def defenses(p,z,lo,target,unit,begin,last):
    """Actual probes followed by actual price departure, then a distinct return."""
    events=[]
    for k in range(begin,last-3):
        if len(events) and k-events[-1]<4:
            continue
        if abs(lo[k]-target)>unit or z[k]<=target:
            continue
        follow=p[k+1:min(k+11,last+1)]
        if follow.size<3 or max(follow)<=target+2*unit:
            continue
        if np.min(z[k:k+3])<=target-unit:
            continue
        events.append(k)
    groups=[]
    for i in events:
        if not groups:
            groups.append(i)
            continue
        a=groups[-1]
        if i-a>=7 and max(p[a:i])>=target+2.5*unit:
            groups.append(i)
    return groups


def observe(bars,e,side):
    q=e-89
    if q<18 or side not in ('long','short'):
        return {}
    begin=q-17
    o,h,l,c=np.asarray([[x[k] for k in ('Open','High','Low','Close')]
                         for x in bars[begin:e+1]],dtype=float).T
    u=float(np.median((h-l)[-90:]))
    if u<=0:
        return {}
    s=1 if side=='long' else -1
    p=s*(o+c)/2
    z=s*c
    lo=l if s==1 else -h
    q-=begin
    last=len(p)-1
    turns=confirmed_turns(p,1.5*u)
    result={}
    early=[k for k,_,side in turns if side==-1 and q-5<=k<=q+6]
    for k in early:
        quote=float(lo[k])
        if p[q]-quote>2.5*u or p[q]<quote-u:
            continue
        if min(z[k:])<quote-u:
            continue
        positions=defenses(p,z,lo,quote,u,k,last)
        if len(positions)<3 or positions[0]>q+8 or positions[-1]<last-31:
            continue
        if not any(q+14<=j<=q+63 for j in positions):
            continue
        if max(p[positions[0]:positions[-1]])<quote+3*u:
            continue
        label=dict(rail=s*quote,side=side,first=positions[0]+begin,last=positions[-1]+begin,
                   probes=[i+begin for i in positions],unit=u,terminal=last+begin,bar90=q+begin)
        result.setdefault('defended_three_epochs',label)
        # Protect against a different, higher region that stayed accepted
        # for a whole section between returns. Use the first two phases to
        # set the old reaction cap, then check only subsequent observations.
        j=positions[1]
        peak=float(max(p[k:j+1]))
        above=(p[j+1:]>peak+u)&(z[j+1:]>peak+u)
        if len(above)>=12 and np.any(np.lib.stride_tricks.sliding_window_view(above,12).all(axis=1)):
            continue
        result.setdefault('no_intervening_accepted_layer',label|dict(old_reaction=s*peak))
    return result


def main():
    stats=Counter()
    outputs=[]
    for r in sources_with_fixed_reference():
        role=r['role']
        stats[role+'/n']+=1
        if r['prior']!='C':
            continue
        result=observe(r['chart']['bars'],r['e'],r['entry'][1])
        if not result:
            continue
        flag='unscored' if r['truth'] is None else 'gain' if r['truth']=='S' else 'loss'
        for arm in result:
            stats[f'{role}/{arm}/{flag}']+=1
        outputs.append(dict(id=r['id'],symbol=r['chart']['symbol'],role=role,
                            truth=r['truth'],observed=result))
    with (HERE/'旧支撑的持续在场预检.json').open('x') as f:
        json.dump(dict(stats=stats,rows=outputs),f,ensure_ascii=False,indent=2,allow_nan=False)
    print(dict(stats))
    print([(r['symbol'],r['truth'],list(r['observed'])) for r in outputs])


if __name__=='__main__':
    main()
