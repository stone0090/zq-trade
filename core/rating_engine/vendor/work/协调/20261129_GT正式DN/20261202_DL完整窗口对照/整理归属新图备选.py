"""Collect varied independent raw geometry around the 90th bar without stored grades."""
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
import runpy
import sys

import numpy as np

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
sys.path.insert(0,str(ROOT/'20261201_DL成交分段'))
from 足长新图抽样 import roster
from scripts.v3_benchmark.modular_v5.contracts import Context,digest
from v3_entry_events import measure_entry


def new_source():
    files=(HERE/'跨时段新事件裸图'/'行情输入.json',
           HERE/'新事件裸图复核'/'行情输入.json')
    return {(x['market'],x['symbol']) for f in files for x in json.loads(f.read_text())}


def description(bars, at, side):
    look=bars[at-140:at+1]
    p=np.asarray([[b[key] for key in ('Open','High','Low','Close')] for b in look])
    o,h,l,c=p.T
    sign=1 if side=='long' else -1
    unit=float(np.median(h[-91:-1]-l[-91:-1]))
    if unit<=0 or sign*(c[-1]-o[-1])<unit:
        return None
    stop=len(look)-int(measure_entry(bars[:at+1],side)['proposal_bars'])
    q=stop-90
    values=(o+c)/2
    first=values[q:q+30]
    middle=values[q+30:q+60]
    final=values[q+60:stop]
    baskets=np.asarray([np.quantile(a,[.1,.5,.9]) for a in (first,middle,final)])
    full=np.quantile(values[q:stop],[.10,.90])
    width=max(full[1]-full[0],unit)
    intersection=min(baskets[0,2],baskets[2,2])-max(baskets[0,0],baskets[2,0])
    support=float(intersection/width)
    rewind=float((max(baskets[:,1])-min(baskets[:,1]))/width)
    carry=float(abs(np.median(first[:8])-np.median(first[-8:]))/width)
    return support-rewind-carry,stop-1+at-140


def collect():
    held=new_source()
    eligible=defaultdict(list)
    for r in roster():
        key=r['market'],r['symbol']
        if key in held:
            continue
        full=r['full']
        bars=full['bars']
        for age in (4,12,20,28,36,44,52,60,68,76):
            at=len(bars)-1-age
            if at<160:
                continue
            candle=bars[at]
            side='long' if candle['Close']>candle['Open'] else 'short'
            values=description(bars,at,side)
            if values is None:
                continue
            score,end=values
            label=bars[at]['time'][:10]
            token=sha256(f'{key}/{bars[at]["time"]}'.encode()).hexdigest()
            eligible[r['market'],side].append((score,token,label,r,at,end))
    return eligible


def main():
    slots=collect()
    chosen=[]
    used=set()
    for (market,side),candidates in sorted(slots.items()):
        known=set()
        candidates.sort(key=lambda item:(item[0],item[1]))
        for percent in (0.15,.50,.85):
            ordinal=int(percent*(len(candidates)-1))
            ordered=sorted(range(len(candidates)),key=lambda j:abs(j-ordinal))
            for j in ordered:
                _,_,day,row,at,end=candidates[j]
                item=market,row['symbol']
                if day in known or item in used:
                    continue
                data=Context.freeze(row['full'],at,side).dataset
                chosen.append(dict(market=market,symbol=row['symbol'],side=side,at=at,
                                   end=end,group_quantile=percent,
                                   prefix=dict(dataset=data,sha256=digest(data))))
                known.add(day)
                used.add(item)
                break
    dest=HERE/'整理归属新图'
    dest.mkdir(exist_ok=True)
    (dest/'单品种裸图').mkdir(exist_ok=True)
    red=dest/'行情输入.json'
    with red.open('x') as f:
        json.dump(chosen,f,ensure_ascii=False,allow_nan=False)
    draw=runpy.run_path(str(ROOT/'20261130_DL反例补样'/'准备裸图.py'))['draw']
    draw.__globals__['OUT']=dest
    for j in chosen:
        print(draw(j),j['market'],j['side'],j['at']+1,(j['end']-89)+1,
              j['prefix']['dataset']['cutoff'],flush=True)
    with (dest/'抽样口径.json').open('x') as f:
        json.dump(dict(n=len(chosen),pools={'/'.join(k):len(v) for k,v in slots.items()},
                       input_sha=sha256(red.read_bytes()).hexdigest(),
                       recipe=sha256(Path(__file__).read_bytes()).hexdigest()),
                  f,indent=2,ensure_ascii=False)


if __name__=='__main__':
    main()
