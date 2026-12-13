from core.rating_engine.paths import VENDOR_WORK_ROOT
from collections import Counter
import json
from pathlib import Path
from scripts.v3_benchmark.modular_v5.contracts import Context, digest

OUT = Path(__file__).resolve().parent
ROOT = OUT.parent
SOURCE = (VENDOR_WORK_ROOT / '研究过程/GT独立判图/20261120_全库复判')


def read(path):
    return json.loads(path.read_text())


def seal(path, value):
    if path.exists():
        assert read(path) == value
    else:
        path.write_text(json.dumps(value, ensure_ascii=False, indent=2))


def rebound(bars, start, end):
    anchor = start
    for i in range(start + 1, end + 1):
        if bars[i]['Low'] < bars[anchor]['Low']:
            anchor = i
        elif bars[i]['Close'] > bars[anchor]['High']:
            return anchor, i
    return None, None


def run():
    example = [dict(Low=l, High=h, Close=c) for l,h,c in
               [(5,7,6), (4,8,7.5), (4,8.5,7.9), (6,9,8.1)]]
    assert rebound(example,0,2) == (None,None) and rebound(example,0,3) == (1,3)
    pairs = read(ROOT/'DL左段起点离开与重返/原价区重返逐例.json')['rows']
    market = read(SOURCE/'读图行情.json')
    measured = []
    for r in pairs:
        ctx = Context.freeze(market[str(r['n'])],r['at'],r['side'])
        assert digest(ctx.dataset) == r['input_sha']
        start, end = r['early'], r['measured_end']
        pivot, confirmed = rebound(ctx.dataset['bars'], start, end)
        measured.append(dict(n=r['n'], sha=r['input_sha'], start=start, end=end,
                             pivot=pivot, confirmed=confirmed))
    seal(OUT/'冻结行情事件.json', measured)
    labels = read(OUT/'登记.json')
    stats, detail = {}, []
    for r,m in zip(pairs,measured):
        truth = labels.get(str(r['n']))
        decision = None if m['pivot'] is None else m['pivot'] < r['late']
        detail.append(dict(**m, late=r['late'], split=r['split'], source=r['cluster'], target=r['keep'],
                           decision=decision, correct=decision == r['keep'], ref=truth))
    contrasts = read(ROOT/'DL两窗判据的无行情对照/等长异源反例.json')
    idx = {(r['n'],r['start'],r['late']):r for r in detail}
    for split in ('development','validation'):
        rs = [r for r in detail if r['split']==split]
        cert = [r for r in rs if r['ref']]
        levels = Counter('correct' if r['pivot']==r['ref'][0] else 'unknown' if r['pivot'] is None else 'wrong' for r in cert)
        two = [r for r in cert if r['ref'][1] is not None]
        both = sum(r['pivot']==r['ref'][0] and r['confirmed']<=r['ref'][1] for r in two)
        pairs_s=[r for r in contrasts if r['split']==split]
        complete=[]
        for c in pairs_s:
            group=[idx[p['n'],p['early'],p['late']] for p in (c['keep'],c['drop'])]
            if all(r['correct'] for r in group):
                complete.append([r['n'] for r in group])
        stats[split]=dict(exact_pivot=dict(levels), named_leg=[both,len(two)],
                          keep=[sum(r['correct'] for r in rs if r['target']),sum(r['target'] for r in rs)],
                          drop=[sum(r['correct'] for r in rs if not r['target']),sum(not r['target'] for r in rs)],
                          same_length=[len(complete),len(pairs_s)], completed=complete)
    seal(OUT/'登记位置与归属.json',dict(stats=stats,rows=detail))
    print(stats)
    print([(r['n'],r['start'],r['late'],r['pivot'],r['confirmed'],r['correct']) for r in detail
           if r['n'] in (59,159,181,151,164,118,2,47)])


if __name__=='__main__':
    run()
