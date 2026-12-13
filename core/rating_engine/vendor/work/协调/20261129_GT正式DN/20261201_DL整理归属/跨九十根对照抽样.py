"""Prepare six unreviewed screenshots from cached market inputs."""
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

from 价格复现的起点排序 import HERE,read
from 缺口两侧结构抽样 import excluded_symbols

ROOT=HERE.parent


def phase_stat(bars,end):
    q=end-89
    if q<40:
        return None
    h,l,o,c=np.asarray([[b[k] for k in ('High','Low','Open','Close')]
                        for b in bars[q-26:end+1]],dtype=float).T
    body=(o+c)/2
    scale=float(np.median(h[-90:]-l[-90:]))
    if scale<=0.:
        return None
    starts=np.median(np.lib.stride_tricks.sliding_window_view(body,9),axis=1)
    travel=float(np.abs(np.diff(starts)).sum())
    early=starts[24:43]
    middle=starts[43:77]
    tail=starts[77:]
    delta=abs(float(np.median(early)-np.median(tail)))/scale
    excursion=float(np.max(np.abs(middle-np.median(tail))))/scale
    closeness=float(np.mean(np.abs(early[:,None]-tail)<=scale))
    if travel/scale<=10 or excursion<2.:
        return None
    return (delta,excursion,closeness)


def exclude_previous(ops,db):
    out=excluded_symbols(ops['sha'])
    out.update((market,symbol.upper()) for market,symbol in
               db.execute('SELECT market,symbol FROM stocks WHERE is_gt_sample=1'))
    for folder,leaf in (
            ('20261201_DL双边复核','两侧实证裸图输入.json'),
            ('20261201_DL双边复核','宽窗实证裸图输入.json'),
            ('20261201_DL宽窗锚点','源外裸图输入.json'),
            ('20261201_DL来路确认','补抽裸图输入.json'),
            ('20261201_DL原始窗','中枢反证裸图输入.json')):
        out.update((r['market'],r['symbol'].upper()) for r in read(ROOT/folder/leaf))
    return out


def main():
    raise RuntimeError("此研究入口未随评级运行时迁入")


if __name__=='__main__':
    main()
