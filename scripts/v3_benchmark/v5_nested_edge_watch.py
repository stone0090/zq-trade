"""Check a narrowly defined watch after an inner break beneath an older outer edge."""
import argparse
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from scipy.signal import find_peaks

from evaluate_v3_frozen import LABELS, fingerprint, read, save
from v5_onset_rank import arrays


def locate(bars, at, side):
    _, high, low, close = arrays(bars, side)
    start = max(0, at - 144)
    unit = max(float(np.median(high[max(0, at-64):at]-low[max(0, at-64):at])), 1e-9)
    peaks = find_peaks(high[start:at], distance=4, prominence=unit)[0] + start
    pairs = []
    for j, end in enumerate(peaks):
        for begin in reversed(peaks[:j]):
            if abs(high[end] - high[begin]) <= unit:
                pairs.append((int(begin), int(end), float(min(high[end],high[begin])), float(max(high[end],high[begin]))))
    if not pairs:
        return {}
    inner = max(pairs, key=lambda pair:(pair[1], pair[0]))
    candidates = [pair for pair in pairs if pair[1]<inner[0] and pair[2]>inner[3]+unit*.5]
    if not candidates:
        return dict(inner=inner)
    outer = min(candidates, key=lambda pair:(pair[2], pair[3]-pair[2], -pair[1]))
    # A previously completed close beyond the outer edge invalidates "still testing".
    tested = np.flatnonzero(high[at:]>=outer[2])+at
    crossed = np.flatnonzero((close[at-1:-1]<=inner[3]) & (close[at:]>inner[3])) + at
    qualifying = bool(len(crossed) and len(tested) and tested[-1]>=crossed[0]
                      and tested[-1]>=len(close)-2 and close[-1]>inner[3]
                      and max(close[crossed[0]:])<=outer[3])
    return dict(inner=inner,outer=outer,cross=crossed.tolist(),tested=tested.tolist(),qualifies=qualifying)


def run(study,source,trial):
    manifest=read(study/'manifest.json')
    data=read(source/'读图行情.json')
    prior=read(trial/'释放可评与止步/断层单路行情结果.json')
    hard={r['n'] for r in read(trial/'完整性与分层.json')['cases'] if r['hard']}
    calibration={r['cluster'] for r in manifest if r['n'] in (131,50)}
    rows=[];stats=defaultdict(Counter)
    for r in manifest:
        n=r['n'];ds=data[str(n)];old=prior[str(n)]
        assert fingerprint(ds)==r['sha']==old['source_sha']
        event=locate(ds['bars'],old['bar'],old['direction'])
        base=pred=old['research_horizon'];truth=r['group'];g=old['grades']
        allowed=g['dl']=='S' and all(g[d] in ('S','A','B') for d in ('pt','lk')) and g['sf'] in ('1st','2nd')
        if allowed and pred==LABELS['other'] and event.get('qualifies'):
            pred=LABELS['fortnight']
        rows.append(dict(n=n,bar=old['bar'],side=old['direction'],event=event,allowed=allowed,
                         pred=pred,old=base,truth=truth,source=ds['cutoff']))
        scopes=['all',r['split']]+(['outside_calibration'] if r['cluster'] not in calibration else [])+(['hard'] if n in hard else [])
        for scope in scopes:
            stats[scope].update(n=1,hit=int(pred==truth),fixed=int(base!=truth==pred),lost=int(pred!=truth==base),
                false=int(truth==LABELS['other']!=pred),missed=int(pred==LABELS['other']!=truth),two_edges=int('outer' in event))
    save(trial/'内外两层压力与末根/逐例回放.json',dict(stats=stats,rows=rows))
    print(dict(stats))
    print([r for r in rows if r['n'] in (50,131)])


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    for k in ('study','source','trial'):
        parser.add_argument(k,type=Path)
    run(**vars(parser.parse_args()))
