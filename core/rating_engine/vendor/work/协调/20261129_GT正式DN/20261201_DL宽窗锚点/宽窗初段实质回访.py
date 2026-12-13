"""Distinguish early range membership from later reuse of just part of the same price zone."""
from collections import Counter
import json

import numpy as np

from 左端先止跌 import HERE,supported_cohorts,read
from 位移后同一宽窗 import evidence as prior_proof


def source_rows():
    actual={r['symbol']:r for r in read(HERE/'前段成交补证冷算.json') if r['kind']=='source-out'}
    for r in read(HERE/'源外裸图输入.json'):
        a=actual[r['symbol']]
        if a['matched'] and a['truth']:
            yield dict(id=r['prefix']['sha256'],role='second-prospective',symbol=r['symbol'],
                       dataset=r['prefix']['dataset'],end=r['end'],prior=a['old']['grades']['dl'],
                       truth=a['truth'])


def run_pairs(mask):
    return np.flatnonzero(mask & np.r_[mask[1:],False])


def witness(bars,end):
    trial=prior_proof(bars,end)[1]
    if trial is None:
        return {},None
    q=end-89
    paid=np.array([(b['Open']+b['Close'])/2 for b in bars[q:end+1]])
    unit=trial['unit']
    later=paid[30:]
    low,high=np.quantile(later,[.1,.9])
    width=max(high-low,unit)
    centers=np.median(np.lib.stride_tricks.sliding_window_view(paid,5),axis=1)
    excess=np.maximum(low-centers,centers-high).clip(min=0)
    # The first paid body levels must be traded again in the later structure.
    # The paid excursion away from them can be broad, provided it does not
    # establish a whole different price range before this return.
    q_paid=float(np.median(paid[:5]))
    matching=run_pairs(np.abs(later-q_paid)<=unit)
    apart=float(np.max(excess)/width)
    diagnostics=dict(q_paid=q_paid, retests=len(matching),outside_in_widths=apart)
    if not len(matching) or apart>.5:
        return diagnostics,None
    ret=int(matching[0])+30
    separation=max(abs(paid[ret]-v) for v in paid[5:ret])
    if separation<max(2*unit,width/2):
        return diagnostics,None
    return diagnostics,dict(**trial,proved_retest=q+ret,first_paid=q_paid,paid_excursion_ratio=apart)


def main():
    rows=list({r['id']:r for r in [*supported_cohorts(),*source_rows()]}.values())
    counts=Counter()
    moves=[]
    for r in rows:
        if r['prior']!='C':
            continue
        role=r['role']
        counts[role+'/C']+=1
        diagnostics,proof=witness(r['dataset']['bars'],r['end'])
        if diagnostics:
            moves.append({k:r[k] for k in ('id','symbol','role','truth')}|
                         dict(diagnostics=diagnostics,proof=proof))
        if proof:
            counts[role+('/gain' if r['truth']=='S' else '/loss')]+=1
    with (HERE/'宽窗初段实质回访预检.json').open('x') as f:
        json.dump(dict(counts=dict(counts),moves=moves),f,ensure_ascii=False,allow_nan=False,indent=2)
    print(dict(counts),[(r['symbol'],r['truth'],bool(r['proof']),r['diagnostics']) for r in moves],flush=True)


if __name__=='__main__':
    main()
