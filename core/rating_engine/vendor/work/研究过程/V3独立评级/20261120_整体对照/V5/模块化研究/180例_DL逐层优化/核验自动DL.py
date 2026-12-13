"""用冻结回执计分。行情选点与参考答案评分分开执行。"""
from collections import Counter, defaultdict
import json
from pathlib import Path

from scripts.v3_benchmark.modular_v5.contracts import Context, DIMS, digest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
STUDY = ROOT.parents[1]


def read(path):
    return json.loads(path.read_text())


def save(name, data):
    path = HERE / name
    encoded = json.dumps(data, ensure_ascii=False, indent=1, allow_nan=False) + '\n'
    if path.exists():
        assert json.loads(encoded) == read(path), path
    else:
        path.write_text(encoded)


def first_departure(bars, at, side, price):
    sign = 1 if side == 'long' else -1
    level = sign * price
    peaks = []
    peak = None
    for bar in bars[max(0, at - 90):at]:
        lower, upper = sorted((sign * bar['Low'], sign * bar['High']))
        close = sign * bar['Close']
        if lower <= level <= upper or peak is not None:
            if upper < level:
                if peak is not None:
                    peaks.append(peak)
                peak = None
            else:
                peak = close if peak is None else max(close, peak)
    if len(peaks) < 2:
        return False, False
    old, new = (sign * bars[j]['Close'] for j in (at - 1, at))
    historical = max(level, *peaks[-2:])
    return old <= level < new, old <= historical < new


def market_choices(meta, base, docs, market):
    outputs = {}
    for m in meta:
        k = str(m['n'])
        b, d, data = base[k], docs[k], market[k]
        assert digest(data) == d['market_sha'] == m['sha']
        original = [b['bar'], b['direction']]
        coords = d['coords']
        index = [v[:2] for v in coords].index(original)
        pool = list(dict.fromkeys([index, *d['order'][:6]]))
        marked = {i: first_departure(data['bars'], *coords[i][:3]) for i in pool}
        arms = {'base': original}
        for j, name in enumerate(('quote', 'historical')):
            matches = [i for i in pool if marked[i][j]]
            new = matches[0] if len(matches) == 1 else index
            arms[name] = coords[new][:2]
        outputs[k] = dict(arms=arms, menu=[coords[i][:2] for i in pool],
                          evidence=[[i, *marked[i]] for i in pool])
    return outputs


def main():
    meta = read(HERE / '正式180例清单.json')
    base = read(ROOT / 'TY同次启动的价带与整理后两次反向收线/相邻反向试价自动182例.json')
    docs = read(ROOT / '当前定位覆盖与排序复核/sealed_market_choices.json')
    market = read(STUDY.parents[1] / 'GT独立判图/20261120_全库复判/读图行情.json')
    choices = market_choices(meta, base, docs, market)
    save('仅行情入口提案.json', choices)
    refs = defaultdict(dict)
    for c in read(STUDY / 'full-visits-cells.json'):
        refs[c['n']][c['dim']] = c
    counts = defaultdict(Counter)
    pairs = defaultdict(lambda: defaultdict(list))
    rows = []
    for m in meta:
        n = m['n']
        k = str(n)
        b, cs, pick = base[k], refs[n], choices[k]
        old = (b['bar'], b['direction'], b['entry_sha'])
        data = market[k]
        assert digest(Context.freeze(data, *old[:2]).dataset) == old[2]
        dl = cs['dl']
        target = (dl['at'], dl['side'], dl['input_sha'])
        assert digest(Context.freeze(data, *target[:2]).dataset) == target[2]
        hits = {d: old == (c['at'], c['side'], c['input_sha']) and b['grades'][d] == c['reference']
                for d, c in cs.items()}
        stats = Counter(n=1, dl_grade_error=int(old == target and not hits['dl']),
                        entry_error=int(old != target), aligned=int(old == target),
                        correct=sum(hits.values()), items=len(cs), exact=int(all(hits.values())),
                        group=int(b['group'] == m['group']))
        for i, dim in enumerate(DIMS):
            prefix = DIMS[:i+1]
            if all(d in cs for d in prefix):
                stats['eligible_'+dim] += 1
                stats['pass_'+dim] += int(all(hits[d] for d in prefix))
        arm_results = {}
        for arm, point in pick['arms'].items():
            same = point == list(target[:2])
            if same:
                assert digest(Context.freeze(data, *point).dataset) == target[2]
            arm_results[arm] = same
            stats['aligned_'+arm] += int(same)
            if same != (old == target):
                pairs[arm][m['split'] + ('_gain' if same else '_loss')].append(n)
        stats['menu_has_dl'] += int(list(target[:2]) in pick['menu'])
        for split in ('all', m['split']):
            counts[split].update(stats)
        rows.append(dict(n=n, split=m['split'], dl=hits['dl'], exact=all(hits.values()),
                         reference=target, actual=old, entry=arm_results))
    assert len(rows) == len(choices) == 180
    assert counts['all']['pass_dl'] == 130 and counts['all']['entry_error'] == 39
    save('首轮计分与逐例得失.json', dict(counts=counts, pairs=pairs, rows=rows))
    print(dict(counts['all']), dict(pairs))


if __name__ == '__main__':
    main()
