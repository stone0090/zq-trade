"""Sample new repeatedly occupied ranges from the existing local chart cache."""
from collections import defaultdict
from contextlib import closing
from hashlib import sha256
import json
import os
import runpy
import sqlite3
import sys

import numpy as np

from 成交分段对照 import HERE, arithmetic, read

ROOT=HERE.parent
sys.path.insert(0,str(ROOT/'20261201_DL整理归属'))
from 跨九十根对照抽样 import exclude_previous


def roster():
    raise RuntimeError("此研究入口未随评级运行时迁入")


def distance(row):
    end=row['end']
    q=end-89
    raw=arithmetic(row['prefix']['dataset']['bars'][q:end+1],row['side'])
    o,h,l,c=raw.T
    unit=float(np.median(h-l))
    if unit<=0:
        return None
    center=(o+c)/2
    lo,hi=np.quantile(center,(.10,.90))
    if hi-lo<2*unit or not lo-unit/2<=center[0]<=hi+unit/2:
        return None
    parts=np.array_split(center,4)
    quartiles=np.stack([np.quantile(part,[.15,.35,.5,.65,.85]) for part in parts])
    a=(quartiles[1:]-quartiles[0])/(hi-lo)
    return float(np.max(np.abs(a).mean(axis=1)))


def run():
    pools=defaultdict(list)
    for row in roster():
        d=distance(row)
        if d is not None:
            pools[row['market'],row['side']].append((d,row))
    docs=[min(rows,key=lambda pair:(pair[0],pair[1]['prefix']['sha256']))[1]
          for _,rows in sorted(pools.items()) if rows]
    dest=HERE/'同价持续新图裸图输入.json'
    with dest.open('x') as handle:
        json.dump(docs,handle,ensure_ascii=False,allow_nan=False)
    lock={'input_sha':sha256(dest.read_bytes()).hexdigest(),
          'script_sha':sha256((HERE/'足长新图抽样.py').read_bytes()).hexdigest(),
          'counts':{f'{m}/{s}':len(rows) for (m,s),rows in pools.items()}}
    with (HERE/'同价持续新图抽样冻结.json').open('x') as handle:
        json.dump(lock,handle,indent=2)
    draw=runpy.run_path(str(ROOT/'20261130_DL反例补样'/'准备裸图.py'))['draw']
    (HERE/'单品种裸图').mkdir(exist_ok=True)
    draw.__globals__['OUT']=HERE
    for row in docs:
        draw(row)
        print(row['market'],row['symbol'],row['side'],row['at']+1,row['end']+1,flush=True)


if __name__=='__main__':
    run()
