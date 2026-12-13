"""Try to witness a ninety-bar range using two supported rails, without forced segmentation."""
from collections import Counter
from itertools import combinations
import json

import numpy as np

from 缺口与实体价层 import HERE, reviewed
from 分段估算独立根数 import inputs
from 本轮基线 import read, points


def swings(body, unit):
    high = low = 0
    motion = 0
    turns = []
    for i, price in enumerate(body):
        if motion >= 0 and price >= body[high]:
            high = i
        if motion <= 0 and price <= body[low]:
            low = i
        if motion >= 0 and body[high]-price >= unit:
            turns.append((high, 1, i))
            motion = -1
            low = i
        elif motion <= 0 and price-body[low] >= unit:
            turns.append((low, -1, i))
            motion = 1
            high = i
    return turns


def witness(bars, end):
    begin = max(0, end-159)
    frame = bars[begin:end+1]
    if len(frame)<90:
        return None
    unit = float(np.median([r['High']-r['Low'] for r in frame[-90:]]))
    if unit<=0:
        return None
    body = np.array([(r['Open']+r['Close'])/2 for r in frame])
    turns = swings(body, unit)
    edges = {d:[(i,j) for i,sign,j in turns if sign==d] for d in (-1,1)}
    matches = []
    for d in (-1,1):
        for ((left,_),(right,confirmed)) in combinations(edges[d],2):
            if len(body)-left<90 or abs(body[left]-body[right])>unit:
                continue
            before = [(i,k) for i,k in edges[-d] if left<i<right]
            after = [(i,k) for i,k in edges[-d] if i>right]
            for (p,_),(q,ack) in ((p,q) for p in before for q in after):
                if q-left+1<90 or abs(body[p]-body[q])>unit:
                    continue
                first_rail = (body[left]+body[right])/2
                other_rail = (body[p]+body[q])/2
                if d*(first_rail-other_rail)<2*unit:
                    continue
                low,high = sorted((first_rail,other_rail))
                stayed=body[left:]
                if np.min(stayed)<low-unit or np.max(stayed)>high+unit:
                    continue
                matches.append(dict(pivots=[begin+i for i in (left,p,right,q)],
                    confirmed=[begin+confirmed,begin+ack], count=q-left+1,
                    rails=[float(low),float(high)],unit=unit))
    return max(matches,key=lambda r:r['count'],default=None)


def newer():
    labels=read(HERE/'两侧实证人工冻结.json')['entries']
    inputs={r['symbol']:r for r in read(HERE/'两侧实证裸图输入.json')}
    for f in sorted((HERE/'两侧实证'/'行情冷算').glob('*.json')):
        output=read(f)
        symbol=output['symbol']
        if not output['matched'] or symbol not in labels:
            continue
        r=inputs[symbol]
        p=output['actual']['updated']['prediction']
        assert points(p)==(r['at'],r['side'],r['prefix']['sha256'])
        yield dict(id=r['prefix']['sha256'],role='second-outside',symbol=symbol,
                   dataset=r['prefix']['dataset'],end=r['end'],prior=p['grades']['dl'],
                   truth=labels[symbol][0])


def main():
    checked=Counter()
    found=[]
    for row in [*inputs(), *reviewed(), *newer()]:
        role=row['role']
        checked[role+'/all']+=1
        if row['prior']=='C':
            checked[role+'/priorC']+=1
        evidence=witness(row['dataset']['bars'],row['end'])
        if evidence is None:
            continue
        checked[role+'/proof']+=1
        if row['prior']=='C':
            checked[role+('/gain' if row['truth']=='S' else '/loss')]+=1
        found.append({k:row[k] for k in ('id','role','symbol','prior','truth')}|dict(evidence=evidence))
    with (HERE/'足长往返成对预检.json').open('x') as f:
        json.dump(dict(counts=dict(checked),found=found),f,ensure_ascii=False,allow_nan=False,indent=2)
    print(dict(checked),flush=True)
    print([(r['symbol'],r['role'],r['prior'],r['truth']) for r in found if r['prior']=='C'],flush=True)


if __name__=='__main__':
    main()
