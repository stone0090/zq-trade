"""Calibrate a more permissive review only within the same observed count-source pattern."""
from collections import Counter,defaultdict
from hashlib import sha256
import json
from pathlib import Path

from 形态输入单因素 import CAPTURE,read

HERE=Path(__file__).resolve().parent
OUT=HERE/'成交价位路径留出.json'
FRESH=HERE/'新来源早期真实输入.json'
GROUP=('v3_count','w32_count','w64_count','w96_count')


def windows():
    v={}
    for r in read(CAPTURE)['rows']:
        v[r['id']]=[r['counts'][x] for x in GROUP]
    for r in read(FRESH)['rows']:
        v[r['id']]=[r['features'][r['keys'].index(x)] for x in GROUP]
    return v


def by_scope(four):
    support=[x>=90 for x in four]
    return bool(support[0]),sum(support[1:])>=2


def main():
    observed=windows()
    common=read(OUT)['predictions']
    source=[r for r in common if r['arm']=='path']
    guards=defaultdict(lambda:defaultdict(dict))
    for r in source:
        scope=r['fold']
        if scope not in ('held-symbol','held-market'):
            continue
        density=by_scope(observed[r['id']])
        estimate=sum(r['p'])/2
        label=r['truth']
        past=guards[density][label].get(r['id'])
        guards[density][label][r['id']]=estimate if past is None else (
               min(estimate,past) if label=='S' else max(estimate,past))
    result={}
    for group,s in guards.items():
        downs=list(s['S'].values())
        ups=list(s['C'].values())
        result[group]=dict(short=min(downs) if len(downs)>=10 else None,
             long=max(ups) if len(ups)>=10 else None,n_S=len(downs),n_C=len(ups))
    score=defaultdict(Counter)
    rows=[]
    for r in source:
        group=by_scope(observed[r['id']])
        bounds=result.get(group,{})
        estimate=sum(r['p'])/2
        old,truth=r['prior'],r['truth']
        low=bounds.get('short')
        high=bounds.get('long')
        after=('C' if old=='S' and low is not None and estimate<low else
               'S' if old=='C' and high is not None and estimate>high else old)
        out=score[r['fold']]
        out.update(n=1,changed=after!=old,gain=old!=truth==after,loss=after!=truth==old)
        if after!=old:
            rows.append(r | dict(estimated=estimate,upper=high,lower=low,shifted=after))
            print(r['fold'],r['symbol'],old,after,truth,round(estimate,4),flush=True)
    with (HERE/'往返特征分来源校准.json').open('x') as f:
        json.dump(dict(groups={str(k):v for k,v in result.items()},metrics=score,changes=rows,
                  source=sha256(OUT.read_bytes()).hexdigest(),code=sha256(Path(__file__).read_bytes()).hexdigest()),
                  f,ensure_ascii=False,allow_nan=False,indent=2)
    print(result,{k:dict(v) for k,v in score.items()},flush=True)


if __name__=='__main__':
    main()
