"""A completed, unreabsorbed release can limit how far the current DL window reaches."""
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path

import numpy as np

from 窗口对照输入 import HERE, read
from 早期DL入力取证 import inputs
from v3_entry_events import measure_entry

FRESH=HERE/'跨时段新事件裸图'
SOURCE=FRESH/'真实行情回执.json'


def consecutive_outside(edge, series, begin, stop):
    active=np.flatnonzero((series[begin:stop-1]>edge)&(series[begin+1:stop]>edge))
    return int(begin+active[0]) if len(active) else None


def side_facts(bars, previous_side, current_side, end, boundary):
    sign=1 if previous_side=='long' else -1
    edge_index,inner_index=('High','Low') if sign==1 else ('Low','High')
    o,h,l,c=(sign*np.asarray([r[k] for r in bars],dtype=float)
             for k in ('Open',edge_index,inner_index,'Close'))
    midpoint=(o+c)/2
    late=len(bars)-1
    evidence=[]
    for j in range(max(64,boundary+1),end-1):
        active={}
        for width in (32,64):
            rail=max(h[j-width:j])
            opposite=min(l[j-width:j])
            if not c[j-1]<=rail<c[j]:
                continue
            if not c[j]>=o[j]:
                continue
            confirmed=consecutive_outside(rail,l,j+1,min(end+1,j+7))
            if confirmed is None:
                continue
            stable=bool(np.all((c[confirmed:end+1]>rail)&(midpoint[confirmed:end+1]>rail)))
            returns=np.flatnonzero((c[confirmed:end+1]<=rail)&(midpoint[confirmed:end+1]<=rail))
            recaptured=int(confirmed+returns[0]) if len(returns) else None
            if (current_side==previous_side and stable and c[late]>rail):
                relation='continuation_without_full_return'
            elif (current_side!=previous_side and recaptured is not None and
                  c[late]<opposite and c[late]<c[recaptured]):
                relation='departed_then_crossed_other_side'
            else:
                continue
            active[width]=dict(rail=float(sign*rail),opposite=float(sign*opposite),
                               confirmed=confirmed,recaptured=recaptured,relation=relation)
        if active:
            evidence.append(dict(prior_close=j,prior_side=previous_side,details=active))
    return evidence


def witness(bars, side):
    end=len(bars)-1-int(measure_entry(bars,side)['proposal_bars'])
    q=end-89
    if q<0:
        return []
    return [i for d in ('long','short') for i in side_facts(bars,d,side,end,q)]


def arrangements():
    for row in inputs():
        chart=row['chart']
        at,side,_=row['point']
        yield dict(id=row['id'],symbol=row['symbol'],role=row['role'],
                   prior=row['prior'],truth=row['truth'],side=side,at=at,bars=chart['bars'][:at+1])
    labeled={x['prefix']['sha256']:x for x in read(FRESH/'行情输入.json')}
    for row in read(SOURCE)['rows']:
        ident=row['input_sha']
        at,side,_,truth=row['reference']
        yield dict(id=ident,symbol=row['symbol'],role='fresh-fixed',
                   prior=row['geometry_grade'],truth=truth,side=side,at=at,
                   bars=labeled[ident]['prefix']['dataset']['bars'][:at+1])


def main():
    counter=defaultdict(Counter)
    ledger=[]
    for row in arrangements():
        role=('training' if row['role']=='development' else
              'fresh-fixed' if row['role']=='fresh-fixed' else 'earlier-supplement')
        s=counter[role]
        s['n']+=1
        s['baseline']+=row['truth']==row['prior']
        if row['prior']!='S':
            continue
        candidates=witness(row['bars'],row['side'])
        if not candidates:
            continue
        for arm,ready in (('any_proven_prior',candidates),
                          ('both_widths_same_event',[c for c in candidates if len(c['details'])==2])):
            if ready:
                s[arm+'/potential_gain']+=row['truth']=='C'
                s[arm+'/potential_loss']+=row['truth']=='S'
        ledger.append({k:row[k] for k in ('id','symbol','role','prior','truth','side','at')}|dict(events=candidates))
    refs=(SOURCE,FRESH/'行情输入.json',Path(__file__))
    with (HERE/'前次释放与当前分段预检.json').open('x') as f:
        json.dump(dict(counts=counter,rows=ledger,
                       hashes={str(x):sha256(x.read_bytes()).hexdigest() for x in refs}),
                  f,ensure_ascii=False,allow_nan=False,indent=2)
    for r in ledger:
        if r['role']!='development':
            print(r['symbol'],r['role'],r['truth'],[(e['prior_close']+1,e['prior_side'],list(e['details']))
                                                  for e in r['events']],flush=True)
    print(dict(counter),flush=True)


if __name__=='__main__':
    main()
