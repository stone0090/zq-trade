"""Compare two actual paid shelves on opposite sides of a single impact."""
from collections import Counter
import json

import numpy as np

from 同向推进的第九十根 import HERE,read,supported_cohorts,source_rows


def new_cases(require_cold=True):
    refs=read(HERE/'补抽人工冻结.json')['refs']
    named={r['symbol']:r for r in read(HERE/'补抽裸图输入.json')}
    folder=HERE/'补抽行情冷算'
    if not require_cold:
        for sym,r in named.items():
            if sym in refs:
                p=r['prefix']
                yield dict(id=p['sha256'],role='new-manual',symbol=sym,dataset=p['dataset'],
                           end=r['end'],prior='S',truth=refs[sym][0])
        return
    for p in sorted(folder.glob('*.json')):
        x=read(p)
        if x['matched'] and x['symbol'] in refs:
            sym=x['symbol'];r=named[sym]
            yield dict(id=x['sha'],role='new-cold',symbol=sym,dataset=r['prefix']['dataset'],
                       end=r['end'],prior=x['actual']['updated']['prediction']['grades']['dl'],
                       truth=refs[sym][0])


def witness(bars,end):
    q=end-89
    if q<20:
        return {}
    cutoff=q-19
    matrix=np.array([[r[k] for k in ('Open','High','Low','Close')] for r in bars[cutoff:end+1]])
    o,h,l,c=matrix.T
    unit=float(np.median((h-l)[-90:]))
    if unit<=0:
        return {}
    result={}
    for s in (1,-1):
        top=s*(h if s==1 else l)
        bottom=s*(l if s==1 else h)
        p=s*(o+c)/2
        for i in range(20,len(o)-11):
            ref=o[i]*s
            finish=c[i]*s
            if finish-c[i-1]*s<3*unit:
                continue
            gap=bottom[i]-top[i-1]
            body=finish-ref
            if gap<unit and body<3*unit:
                continue
            pre=p[i-19:i]
            post=p[i+1:]
            border=float(np.max(pre))
            advance=float(np.min(post)-border)
            if advance<unit:
                continue
            if finish<=border+unit or min(c[i+1:]*s)<=border:
                continue
            edge_price=float(np.max(p[19:i]))
            stayed_before=p[19] <= border and edge_price <= border+unit
            # If the 90th bar is itself on the new side, require an
            # intervening occupation of the old side and a complete move
            # out of it. Real returns that refill its price region fail above.
            proven=bool(stayed_before or i-19>=30 and
                         np.min(p[i-29:i])<=border-unit and
                         np.max(p[i-29:i])<=border+unit)
            if not proven:
                continue
            rec=dict(q=q,old_edge=s*border,new_edge=s*float(np.min(post)),jump=i+cutoff,
                     length=end-(i+cutoff)+1,unit=unit,signed_gap=float(gap),signed_body=float(body),
                     separation=advance,side=s,prior_q_region=bool(stayed_before))
            result.setdefault('body_or_gap',rec)
            if gap>=unit:
                result.setdefault('gap',rec)
            if gap<=0 and body>=3*unit:
                result.setdefault('only_body',rec)
            if stayed_before:
                result.setdefault('q_in_old',rec)
    return result


def main():
    counts=Counter()
    actions=[]
    for r in list({r['id']:r for r in [*supported_cohorts(),*source_rows(),*new_cases(False)]}.values()):
        if r['prior']!='S':
            continue
        role=r['role']
        counts[role+'/S']+=1
        proof=witness(r['dataset']['bars'],r['end'])
        if proof:
            actions.append({k:r[k] for k in ('id','symbol','role','truth','prior')}|dict(proof=proof))
        for p in proof:
            counts[role+'/'+p+('/gain' if r['truth']=='C' else '/loss')]+=1
    with (HERE/'单根收盘换层预检.json').open('x') as f:
        json.dump(dict(counts=dict(counts),changes=actions),f,ensure_ascii=False,allow_nan=False,indent=2)
    print(dict(counts),flush=True)
    print([(r['symbol'],r['role'],r['truth'],list(r['proof'])) for r in actions],flush=True)


if __name__=='__main__':
    main()
