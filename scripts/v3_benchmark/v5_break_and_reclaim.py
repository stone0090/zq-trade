"""Trace a compact shelf from its last bars to the next launch, including intervening damage."""
import argparse
import csv
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

from evaluate_v3_frozen import fingerprint, read, save
from v3_entry_events import measure_entry
from v5_onset_rank import arrays


def shelf(prices, start, end, launch):
    op, high, low, close = prices
    unit = max(float(np.median(high[start-35:start]-low[start-35:start])),1e-8)
    body_lower = np.minimum(op[start:end+1],close[start:end+1])
    body_upper = np.maximum(op[start:end+1],close[start:end+1])
    lower,upper = body_lower.min(),body_upper.max()
    length=end-start+1
    footprint=(upper-lower)/unit
    drift=abs(np.mean(close[max(start,end-1):end+1])-np.mean(close[start:min(start+2,end+1)]))/unit
    travel=np.max(np.abs(np.diff(close[start:end+1])))/unit
    score=np.log1p(length)/(1+footprint+drift+travel)/(1+.09*(launch-end-1))
    damage=touch=settle=None
    run=0
    for i in range(end+1,launch):
        if damage is None:
            if close[i] < lower-.15*unit:
                damage=i
        elif lower-.05*unit <= close[i] <= upper+.15*unit:
            if touch is None:touch=i
            run+=1
            if run>=3 and settle is None:settle=i
        else:
            run=0
    return dict(start=start,end=end,launch=launch,unit=unit,zone=[float(lower),float(upper)],
                score=float(score),damage=damage,touch=touch,settle=settle)


def choose(prices,launch):
    pool=[shelf(prices,end-length+1,end,launch) for end in range(launch-14,launch)
          for length in range(2,9) if end-length>=35]
    return max(pool,key=lambda r:r['score'])


def run(study,source,trial):
    directory=trial/'整理中断与承接'
    records=list(csv.DictReader((directory/'判项.tsv').read_text().splitlines(),delimiter='\t'))
    meta={r['n']:r for r in read(study/'manifest.json')}
    ds=read(source/'读图行情.json')
    stats=defaultdict(Counter);out=[]
    for row in records:
        n,start,end,launch,lo,hi=(int(row[k]) for k in ('n','start','end','launch','adverse_from','adverse_to'))
        market=ds[str(n)]
        assert fingerprint(market)==meta[n]['sha']
        bars=market['bars'][:min(launch+1,len(market['bars']))]
        assert end<launch<=len(bars)
        prices=arrays(bars,'long')
        auto=len(bars)-int(measure_entry(bars,'long')['proposal_bars'])
        answers={'given':shelf(prices,start,end,launch),'choose':choose(prices,launch),'auto':choose(prices,auto)}
        note=read(source/f'{n:03}_逐维精读.json')
        assert fingerprint(note)==meta[n]['annotation_sha']
        for mode,ans in answers.items():
            hit=ans['damage'] is None if lo<0 else ans['damage'] is not None and lo<=ans['damage']<=hi
            # Correctly predicting "no break" elsewhere is insufficient for a structural match.
            span=abs(ans['start']-start)<=1 and abs(ans['end']-end)<=1
            for group in ('all',meta[n]['split'],'empty' if launch==end+1 else 'observed'):
                stats[mode+'/'+group].update(cases=1,event=int(hit),span=int(span),both=int(hit and span))
        out.append(dict(n=n,expected=row,answers=answers,source_sha=meta[n]['sha'],split=meta[n]['split'],
                        prefix_sha=fingerprint({**market,'bars':bars,'cutoff':bars[-1]['time']})))
    save(directory/'事件回放.json',dict(stats=stats,rows=out))
    print(dict(stats))


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ('study','source','trial'):p.add_argument(k,type=Path)
    run(**vars(p.parse_args()))
