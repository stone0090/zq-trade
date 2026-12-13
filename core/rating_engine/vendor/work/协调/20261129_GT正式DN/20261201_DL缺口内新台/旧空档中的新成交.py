"""Recognize a new traded shelf inside a previous empty range, after an opposite gap."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys

import numpy as np

HERE=Path(__file__).resolve().parent
for tag in ('同价正反初判','双次收线'):
    sys.path.insert(0,str(HERE.parent/('20261201_DL'+tag)))
from 同价配对的九十根初判 import arithmetic, external, sources_with_fixed_reference, read
from 已验研究基线 import accepted
from 穿远端收线候选 import HERE as CLOCK, BASE
from v3_entry_events import measure_entry


def argument(chart,at,side):
    bars=chart['bars'][:at+1]
    end=at-int(measure_entry(bars,side)['proposal_bars'])
    return bars,end,side


def witness(bars,end,side):
    q=end-89
    if q<15 or side not in ('long','short'):
        return {}
    raw=arithmetic(bars[:end+1],side)
    o,h,l,c=raw.T
    unit=float(np.median((h-l)[q:]))
    if unit<=0:
        return {}
    paid=(o+c)/2
    a_gaps=np.flatnonzero(l[:-1]-h[1:]>=unit)+1
    b_gaps=np.flatnonzero(l[1:]-h[:-1]>=unit)+1
    detected={}
    for older in reversed(a_gaps):
        if not q<older<=end-8:
            continue
        a=float(h[older])
        b=float(l[older-1])
        outside=(c<=a)&(paid<=a)
        inside=(c>a)&(c<b)&(paid>a)&(paid<b)
        for new in range(end-4,older+2,-1):
            # All completed trades in each shelf agree on whether the old
            # hole was still empty. Extremes only define the initial gaps.
            if not (np.all(outside[older:new]) and np.all(inside[new:])):
                continue
            record=dict(old=int(older),new=new,q=q,end=end,range=(a,b),unit=unit,
                        width=float((b-a)/unit),phase_count=end-new+1,
                        later_gap=float((l[new]-h[new-1])/unit),
                        old_count=new-int(older))
            detected.setdefault('settled_inside',record)
            if new in b_gaps:
                detected.setdefault('opposite_gap',record)
                if np.all(o[new:]>a) and np.all(o[new:]<b):
                    detected.setdefault('all_paid_bodies',record)
                if h[new:][0]<b and np.all(l[new:]>a):
                    detected.setdefault('gap_and_wrapped_wicks',record)
    return detected


def train():
    records,state=accepted('development')
    for row in records:
        p=state[row['id']]['prediction']
        at,side,sha=BASE.points(p)
        if side not in ('short','long') or not at:
            continue
        c=next(x for x in row['reference']['cells'] if x['dim']=='dl')
        ref=(c['at'],c['side'],c['input_sha'])
        truth=c['reference']
        yield dict(role='development',id=row['id'],truth=truth if BASE.points(p)==ref else None,
                   chart=row['dataset'],prior=p['grades']['dl'],entry=BASE.points(p),
                   e=argument(row['dataset'],at,side)[1])


def new_clock():
    markets={r['symbol']:r['full'] for r in read(CLOCK/'重过原边新图裸图输入.json')}
    signals=read(CLOCK/'穿远端收线补证冷算.json')['rows']
    for x in signals:
        at,side,sha,prior=x['scores']['after']
        if len(x['ref'])!=1 or tuple(x['ref'][0][:3])!=(at,side,sha):
            continue
        chart=markets[x['symbol']]
        yield dict(role='clock-supplement',id=sha,chart=chart,entry=(at,side,sha),
                   truth=x['ref'][0][-1],prior=prior,e=argument(chart,at,side)[1])


def test_cases():
    yield from train()
    for r in [*sources_with_fixed_reference(),*external()]:
        if r['role']!='development':
            yield r
    yield from new_clock()


def run():
    tally=Counter()
    saved=[]
    for row in test_cases():
        role=row['role']
        tally[role+'/n']+=1
        found=witness(row['chart']['bars'],row['e'],row['entry'][1])
        if row['prior'] in ('C','S') and row['truth'] in ('C','S'):
            tally[role+'/S']+=row['prior']=='S'
            tally[role+'/C']+=row['prior']=='C'
        if not found:
            continue
        for key in found:
            label='unrated' if row['truth'] is None else 'preserved' if row['prior']=='C' else (
                'gain' if row['truth']=='C' else 'loss')
            tally[f'{role}/{key}/{label}']+=1
        saved.append({k:row[k] for k in ('id','role','entry','prior','truth')}|
                     dict(symbol=row['chart']['symbol'],witness=found))
    report=dict(counts=dict(tally),rows=saved,sha=sha256(Path(__file__).read_bytes()).hexdigest())
    with (HERE/'旧空档重新成交预检.json').open('x') as handle:
        json.dump(report,handle,ensure_ascii=False,indent=2,allow_nan=False)
    print(report['counts'],flush=True)
    for r in saved:
        print(r['role'],r['symbol'],r['truth'],r['prior'],list(r['witness']),flush=True)


if __name__=='__main__':
    run()
