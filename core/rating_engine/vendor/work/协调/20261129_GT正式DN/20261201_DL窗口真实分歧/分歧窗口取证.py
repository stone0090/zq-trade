"""Measure the two actual windows at the same frozen entry and draw new disagreements."""
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import runpy
import sqlite3
import sys

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
for name in ('缺口内新台','成交分段'):
    sys.path.insert(0,str(ROOT/('20261201_DL'+name)))
from 空档新台候选 import upstream
from 足长新图抽样 import roster

WINDOWS=('selected_structure','balance_envelope_32','balance_envelope_64','balance_envelope_96')


def width(span,end):
    if span is None:
        return 0
    left,right=span
    return max(0,min(end,right)-left+1)


def bounds(row):
    w=upstream.clock.runtime()
    e,t,s=row['end'],row['at'],row['side']
    chart=row['full']
    with w.deps.threadpool_limits(limits=1):
        ctx,spans,counts,band=w.ty.bank.engine.observations(chart,t,s)
    assert w.deps.digest(ctx.dataset)==row['prefix']['sha256']
    fixed={k:width(spans.get(k),e) for k in WINDOWS}
    intervals={k:list(map(int,spans[k])) if spans.get(k) is not None else None for k in WINDOWS}
    return dict(counts=fixed,intervals=intervals,raw={k:int(v) if v is not None else None for k,v in counts.items()})


def run():
    raise RuntimeError("此研究入口未随评级运行时迁入")


if __name__=='__main__':
    run()
