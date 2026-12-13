"""A late touch of an abandoned layer is not a continuous 90-bar adjustment."""
from collections import Counter
from itertools import groupby
import json
from pathlib import Path

import numpy as np

from 往返开发对照 import BASE, HERE, PREV, baseline, expected, points, source


def contiguous(flags, left=0):
    cursor=left
    for flag,items in groupby(flags):
        count=sum(1 for _ in items)
        if flag:
            yield cursor,cursor+count-1
        cursor+=count


def facts(bars,end):
    q=end-89
    if q<20:
        return None
    o,h,l,c=np.asarray([[b[f] for f in ('Open','High','Low','Close')] for b in bars[:end+1]]).T
    body=(o+c)/2
    unit=float(np.median((h-l)[q:end+1]))
    if unit<=0:
        return None
    low,high=np.quantile(body[q-9:q+10],[.10,.90])
    # Before/after anchors must trade within the band, and a sustained
    # change of level must leave the whole initial band.
    low=float(low-unit/2)
    high=float(high+unit/2)
    in_band=(body>=low)&(body<=high)
    if not in_band[q]:
        return None
    signals=[]
    for sign in (1,-1):
        out=(body>high+unit) if sign==1 else (body<low-unit)
        for first,last in contiguous(out[q+1:],q+1):
            if last-first+1<16:
                continue
            later=list(contiguous(in_band[last+1:],last+1))
            resumed=[(i,j) for i,j in later if j-i+1>=2]
            if not resumed:
                continue
            first_back=resumed[0][0]
            if end-first_back+1>24:
                continue
            # Complete renewals on both sides of the initial level are
            # coarser evidence than a single revisit and stay admissible.
            returning=body[first_back:end+1]
            if np.min(returning)<low-unit and np.max(returning)>high+unit:
                continue
            signals.append(dict(q=q,old=[low,high],departure=[first,last],back=[first_back,end],
                                unit=unit,side=sign,repeated_declared=len(resumed)))
    return max(signals,key=lambda r:r['departure'][1]-r['departure'][0],default=None)


def main():
    d,orig=baseline('development')
    cases=[]
    for r in d:
        k=r['id']
        p=orig[k]['prediction']
        old=source.read(BASE/'development-实际结构'/f'{k}.json')
        assert points(p)==points(old['live'])
        truth=old['truth']
        cases.append(dict(id=k,dataset=r['dataset'],end=old['auto']['end'],
                          aligned=points(p)==expected(truth)[:3],truth=truth['reference'],
                          before=p['grades']['dl'],scope='development'))
    docs=source.read(PREV/'未回补整根缺口全补证对照.json')['supplemental']
    by_symbol={x['symbol']:x for x in source.read(PREV/'跨市场补证裸图输入.json')}
    for r in docs:
        q=by_symbol[r['symbol']]
        cases.append(dict(id=q['prefix']['sha256'],dataset=q['prefix']['dataset'],end=q['end'],
                          aligned=r['same_entry'],truth=r['truth'],before=r['before'],scope='auxiliary'))
    result=[]
    stats=Counter()
    for r in cases:
        p=r['before']
        t=r['truth']
        if r['aligned']:
            stats[(r['scope'],'n')]+=1
            stats[(r['scope'],'initial_correct')]+=p==t
        witness=facts(r['dataset']['bars'],r['end'])
        if not witness:
            continue
        after='C' if p=='S' else p
        if p!=after and r['aligned']:
            stats[(r['scope'],'gain' if after==t else 'loss')]+=1
        row={k:r[k] for k in ('id','end','aligned','truth','before','scope')}|dict(
            symbol=r['dataset']['symbol'],witness=witness,after=after)
        result.append(row)
    table={'/'.join(k):v for k,v in stats.items()}
    print(table, flush=True)
    for r in result:
        if r['aligned']:
            print(r['scope'],r['symbol'],r['truth'],r['before'],r['after'],r['witness']['departure'],flush=True)
    with (HERE/'久离后回访开发对照.json').open('x') as f:
        json.dump(dict(scores=table,selected=result),f,ensure_ascii=False,allow_nan=False,indent=2)


if __name__=='__main__':
    main()
