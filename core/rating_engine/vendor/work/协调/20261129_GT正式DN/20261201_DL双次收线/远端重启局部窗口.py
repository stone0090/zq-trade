"""After a completed return, locate the first close through the previous excursion's edge."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path

import numpy as np

from 原边重新收穿 import HERE, evidence, read, sources, proposals


def outer(bars,old,candidates=None,arm='old_window'):
    a,side=old
    inner=evidence(bars,old).get('swing_only')
    if inner is None:
        return {}
    sign=1 if side=='long' else -1
    o,h,l,c=np.array([[sign*v[k] for v in bars] for k in
                       ('Open','High' if sign==1 else 'Low','Low' if sign==1 else 'High','Close')])
    i=inner['at']
    back=inner['returned'][0]
    # Include the previous completed overshoot, and preserve any intervening
    # farther test until the first confirmed close through it.
    edge=float(max(h[a:back]))
    if c[i]>edge or i+3>=len(c):
        return {}
    if np.max(c[back:i+1])>edge:
        return {}
    first=None
    pending=edge
    stop=a+46 if arm in ('old_window','local_acceptance') else i+13
    for j in range(i+1,min(stop,len(c))):
        if c[j]>pending and c[j]>o[j]:
            first=j
            break
        pending=max(pending,h[j])
    if first is None or first<i+3:
        return {}
    target=(first,side)
    if candidates is not None and target not in candidates:
        return {}
    unit=float(np.median((h-l)[a-32:a]))
    if unit<=0:
        return {}
    if arm in ('local_acceptance','independent_window'):
        confirmed=c[first+1:first+3]
        if len(confirmed)<2 or not np.all(confirmed>edge):
            return {}
    elif c[-1]<edge:
        return {}
    proof=dict(at=first,side=side,old=a,inner=i,reset=list(inner['returned']),rail=inner['price'],
               excursion_edge=float(sign*edge),confirmed_edge=float(sign*pending),
               margin=float((c[first]-pending)/unit),bars_to_outer=first-i)
    return proof


def fresh():
    path=HERE/'重过原边新图裸图输入.json'
    manual=read(HERE/'重过原边新图人工冻结.json')
    assert manual['input_sha']==sha256(path.read_bytes()).hexdigest()
    before={d['symbol']:d for d in read(HERE/'重过原边新图冷算.json')['docs']}
    for record in read(path):
        symbol=record['symbol']
        date=before[symbol]
        label=manual['refs'][symbol]
        if label is None:
            refs=[]
        else:
            positions,side,g=label
            refs=[(p,side,None,g) for p in positions]
        yield dict(role='new-source',chart=record['full'],id=date['source'],
                   previous=dict(zip(('bar','direction','entry_sha','grade'),date['before'],strict=True)),refs=refs)


def run():
    cases=list(sources())+list(fresh())
    counts=Counter()
    picked=[]
    for r in cases:
        role=r['role']
        counts[role+'/n']+=1
        p=r['previous']
        old=p['bar'],p['direction']
        chart=r['chart']
        arms=('old_window','restart_window','local_acceptance','independent_window')
        proofs={arm:outer(chart['bars'],old,arm=arm) for arm in arms}
        if not any(proofs.values()):
            continue
        points,_=proposals(chart)
        avail={tuple(v[:2]) for v in points}
        for arm,proof in proofs.items():
            if not proof:
                continue
            target=(proof['at'],proof['side'])
            if target not in avail:
                continue
            references={tuple(q[:2]) for q in r['refs']}
            if len(references)!=1:
                kind='ambiguity'
            else:
                kind='gain' if target in references and old not in references else (
                     'loss' if old in references and target not in references else 'miss')
            counts[f'{role}/{arm}/{kind}']+=1
            picked.append(dict(symbol=chart['symbol'],role=role,id=r['id'],proof=proof,old=old,
                               refs=r['refs'],outcome=kind,arm=arm))
    doc=dict(counts=dict(counts),picked=picked,code_sha=sha256(Path(__file__).read_bytes()).hexdigest())
    with (HERE/'回摆远端双因素预检.json').open('x') as handle:
        json.dump(doc,handle,allow_nan=False,indent=2)
    print(doc['counts'])
    print([(r['symbol'],r['role'],r['arm'],r['outcome'],r['proof']['at']+1) for r in picked])


if __name__=='__main__':
    run()
