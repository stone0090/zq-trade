"""Draw fresh frozen charts around gaps with and without durable two-sided relocation."""
from collections import defaultdict
from contextlib import closing
from hashlib import sha256
import json
import os
from pathlib import Path
import runpy
import sqlite3
import sys

import numpy as np

from 缺口与实体价层 import HERE, reviewed
from 本轮基线 import BASE, FOLLOW, SUPPLEMENT, read

ROOT = HERE.parent
PRIOR = HERE.parent / '20261201_DL价区接续'


def paid_relocation(bars, end):
    candles = np.array([[r[k] for k in ('Open', 'High', 'Low', 'Close')] for r in bars[:end+1]])
    if len(candles) < 120:
        return None
    op, hi, lo, cl = candles.T
    unit = float(np.median((hi-lo)[-90:]))
    if unit <= 0:
        return None
    body = (op+cl)/2
    candidates = []
    for sign, step in ((1, lo[1:]-hi[:-1]), (-1, lo[:-1]-hi[1:])):
        for j in np.flatnonzero(step >= unit):
            split = int(j)+1
            if not 28 <= end-split+1 < 90:
                continue
            old = sign*body[split-30:split]
            new = sign*body[split:end+1]
            old_levels = [np.quantile(v, [.2, .8]) for v in np.array_split(old, 2)]
            new_levels = [np.quantile(v, [.2, .8]) for v in np.array_split(new, 2)]
            clearance = (min(v[0] for v in new_levels)-max(v[1] for v in old_levels))/unit
            candidates.append(dict(split=split, direction=sign, clearance=float(clearance),
                                   normalized_gap=float(step[j]/unit)))
    return max(candidates,key=lambda r:r['normalized_gap'],default=None)


def excluded_symbols(sha):
    sources = [BASE/'平台补证候选.json', BASE/'足长补证候选.json',
               FOLLOW/'开发补充裸图输入.json', SUPPLEMENT/'跨市场补证裸图输入.json',
               HERE/'接续反例裸图输入.json']
    names = {(r['market'], r['symbol'].upper()) for source in sources for r in read(source)}
    names.update((r['market'],r['symbol'].upper()) for r in read(PRIOR/'较早会话采样.json')['rows'])
    for spec in read(ROOT/'20261130_DL反例补样'/'来源输入.json')['holdout_catalogs']:
        f = Path(spec['path'])
        assert sha(f) == spec['sha']
        names.update((r['market'],r['symbol'].upper()) for r in read(f)['cases'])
    return names


def main():
    raise RuntimeError("此研究入口未随评级运行时迁入")


if __name__=='__main__':
    main()
