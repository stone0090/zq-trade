"""Look for a completed move before the age cutoff, with the entire balance on its new side."""
from collections import Counter
import json

import numpy as np

from 左端先止跌 import HERE, supported_cohorts


def consecutive(selected):
    return np.flatnonzero(selected & np.r_[selected[1:],False])


def evidence(bars,end):
    q=end-89
    if q<50:
        return {}, None
    candles=np.array([[r[k] for k in ('Open','High','Low','Close')] for r in bars[q-50:end+1]])
    o,h,l,c=candles.T
    paid=(o+c)/2
    unit=float(np.median(h[-90:]-l[-90:]))
    if unit<=0:
        return {}, None
    votes=Counter()
    features=[]
    for sign in (1,-1):
        top=sign*(h if sign==1 else l)
        bottom=sign*(l if sign==1 else h)
        p=sign*paid
        age_limit=50
        for i in range(20,age_limit-4):
            # A single very large body or full gap marks the old move.
            impulse=sign*(c[i]-o[i])
            gap=bottom[i]-top[i-1]
            if impulse<4*unit and gap<unit:
                continue
            votes['old_move']+=1
            old_high=float(np.max(p[i-20:i]))
            if float(np.min(p[i+1:]))<old_high+unit:
                continue
            votes['held_new_side']+=1
            # Compare wider accepted centers rather than the latest tight parent.
            early,late=p[age_limit:age_limit+30],p[-30:]
            elo,ehi=np.quantile(early,[.1,.9])
            llo,lhi=np.quantile(late,[.1,.9])
            width=float(max(ehi,lhi)-min(elo,llo))
            if width<3*unit:
                continue
            overlap=float(min(ehi,lhi)-max(elo,llo))
            if overlap<=unit:
                continue
            votes['common_wide_range']+=1
            smooth=np.median(np.lib.stride_tricks.sliding_window_view(p[age_limit:],5),axis=1)
            if np.min(smooth)<min(elo,llo)-unit or np.max(smooth)>max(ehi,lhi)+unit:
                continue
            votes['no_second_migration']+=1
            lo=max(elo,llo)
            hi=min(ehi,lhi)
            mid=(lo+hi)/2
            below=consecutive(p[age_limit:]<mid)
            above=consecutive(p[age_limit:]>mid)
            if not len(below) or not len(above):
                continue
            turns=np.sort(np.r_[below,above])
            states=p[age_limit:][turns]>mid
            if np.count_nonzero(states[1:]!=states[:-1])<3:
                continue
            features.append(dict(old_move=q-50+i,anchor=q,unit=unit,orientation=sign,
                                 band=sorted([float(sign*min(elo,llo)),float(sign*max(ehi,lhi))]),
                                 shared_width=overlap, before=float(sign*old_high),
                                 paid_clearance=float(np.min(p[i+1:])-old_high)))
    return dict(votes),max(features,key=lambda r:r['paid_clearance'],default=None)


def main():
    roster=list({r['id']:r for r in supported_cohorts()}.values())
    score=Counter()
    changes=[]
    probes=[]
    for r in roster:
        role=r['role']
        fields={k:r[k] for k in ('id','role','symbol','prior','truth')}
        tests,witness=evidence(r['dataset']['bars'],r['end'])
        if role!='development':
            probes.append(fields|dict(stages=tests,witness=witness))
        score[role+'/n']+=1
        if r['prior']!='C':
            continue
        score[role+'/C']+=1
        if witness:
            score[role+('/gain' if r['truth']=='S' else '/loss')]+=1
            changes.append(fields|dict(witness=witness))
    with (HERE/'位移后同一宽窗预检.json').open('x') as f:
        json.dump(dict(scores=dict(score),changes=changes,probes=probes),f,ensure_ascii=False,
                  allow_nan=False,indent=2)
    print(dict(score),flush=True)
    print([(r['symbol'],r['role'],r['truth']) for r in changes],flush=True)


if __name__=='__main__':
    main()
