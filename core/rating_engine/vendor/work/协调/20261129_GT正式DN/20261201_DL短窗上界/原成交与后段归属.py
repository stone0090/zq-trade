"""Use a possible change only when the new regime is independently confirmed."""
from collections import Counter
import json

import numpy as np

from 连续成交层的上界 import HERE,detect
from 保留九十根只换左侧行情 import ARMS,observe
from 价格复现的起点排序 import read


def new_area_only(bars,p):
    q,t=p['q'],p['start']
    s=p['side']
    low=p['minimum_new_quantile']
    candles=bars[q:t]
    paid=np.array([s*(b['Open']+b['Close'])*.5 for b in candles])
    closes=np.array([s*b['Close'] for b in candles])
    active=(paid>=low)&(closes>=low)
    return not bool(np.any(active[:-1]&active[1:]))


def shorter_than_upper(proof,ranges):
    return all(0<r.get('selected_structure',0)<=proof['age'] for r in ranges.values())


def witness(chart,old,end):
    if old['grades']['dl']!='S':
        return None
    data=chart['bars']
    facts=detect(data,end).get('persistent')
    if not facts or not new_area_only(data,facts):
        return None
    d=dict(chart=chart,prior='S',truth=None,e=end,id='',role='research',
           entry=(old['bar'],old['direction'],old['entry_sha']))
    test=observe(d)
    if not test or not shorter_than_upper(facts,test['ages']):
        return None
    assert tuple(map(int,test['ages']))==ARMS
    return dict(physical=facts,by_left_context=test['ages'])


def main():
    from 连续成交层的上界 import from_development,from_supplementary
    records={r['id']:r for r in [*from_development(),*from_supplementary()]}
    visibility={r['id']:r for r in read(HERE/'固定九十根左侧对照.json')['cases']}
    movements=read(HERE/'持续成交层预检.json')['changes']
    stages=[]
    c=Counter()
    for m in movements:
        r=records[m['id']]
        h=visibility.get(m['id'])
        if not h:
            continue
        z=m['facts']['persistent']
        if not h['tested']['main_all']:
            continue
        before=new_area_only(r['chart']['bars'],z)
        roots=shorter_than_upper(z,h['ages'])
        group='gain' if r['truth']=='C' else 'loss' if r['truth']=='S' else 'unscored'
        for name,p in (('moves_and_age',True),('orig_not_settled',before),
                       ('windows_inside_new',roots),('joint',before and roots)):
            if p:
                c[f'{r["role"]}/{name}/{group}']+=1
        stages.append({k:m[k] for k in ('id','symbol','role','truth')}
                      |dict(old_area_distinct=before,starts_after_reset=roots,accepted=roots and before,
                            physical=z,by_left_context=h['ages']))
    with (HERE/'新成交归属联合预检.json').open('x') as f:
        json.dump(dict(counts=dict(c),cases=stages),f,ensure_ascii=False,allow_nan=False,indent=2)
    print(dict(c),[(x['symbol'],x['accepted']) for x in stages],flush=True)


if __name__=='__main__':
    main()
