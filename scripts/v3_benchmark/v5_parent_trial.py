"""Paired offline V5 experiment. Only the scorer may read reference grades."""
import argparse
import json
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

from evaluate_v3_frozen import analyze, classify, fingerprint, LABELS, read, save, validate_input
from v3_candidate_replay import raw_calibrated
from v3_entry_benchmark import features
from v3_entry_events import DIMS, gated, measure_entry, measure_repeated_tests


def window_facts(bars, start, end, side):
    price = bars[start:end + 1]
    if len(price) < 6:
        return None
    sign = 1 if side == 'long' else -1
    high, low = (sign * np.array([r[k] for r in price]) for k in
                 (('High', 'Low') if sign == 1 else ('Low', 'High')))
    close = sign * np.array([r['Close'] for r in price])
    level = float(np.quantile(high, .90))
    floor = float(np.quantile(low, .10))
    unit = max(float(np.median(high-low)), 1e-8)
    width = max(level-floor, unit)
    contacts = []
    active = False
    for i, (h, l) in enumerate(zip(high, low)):
        if not active and h >= level - .35 * unit:
            active = True
            contacts.append(start+i)
        elif active and h < level - .35 * unit and l < level - max(1.5*unit, .18*width):
            active = False
    bands = np.array([np.quantile(part, [.1, .9]) for part in np.array_split(close, 3)])
    overlap = max(0., min(bands[:, 1])-max(bands[:, 0])) / max(np.ptp(bands), unit)
    return dict(start=int(start), end=int(end), count=len(price), visits=len(contacts),
                visits_at=contacts, overlap=float(overlap), edge=sign*level, width=width)


def parent_candidates(bars, side, main, starts):
    choices = {}
    for name, span in [('旧窗', main), ('短层', [starts[0], len(bars)-2]),
                       ('宽层', [starts[-1], len(bars)-2])]:
        if not span or not 0 <= span[0] <= span[1] < len(bars) or tuple(span) in choices:
            continue
        facts = window_facts(bars, *span, side)
        if facts and (name == '旧窗' or facts['visits'] >= 2):
            choices[tuple(span)] = dict(name=name, **facts)
    return list(choices.values())


def entry(ds, at, side, profile):
    bars = ds['bars'][:at+1]
    prefix = {**ds, 'bars': bars, 'cutoff': bars[-1]['time']}
    digest = fingerprint(prefix)
    raw = analyze(dict(dataset=prefix, sha256=digest), side)
    main = raw['structure']['main']
    metrics, starts = features(bars, side, main)
    metrics.update(measure_entry(bars, side))
    metrics.update(measure_repeated_tests(bars, side))
    grades = raw_calibrated(profile, metrics, raw['grades'])
    candidates = parent_candidates(bars, side, main, starts)
    wide = max(candidates, key=lambda c: (c['visits'], c['overlap']), default=None)
    single = next((c for c in candidates if c['name'] == '旧窗'), None)
    result = dict(sha=digest, at=at, side=side, candidates=candidates, raw=grades, prior=gated(grades))
    result['control'] = dict(window=single, grades=gated(grades))
    for arm, selected in [('a', single), ('b', wide)]:
        dl = '待定' if selected is None else ('S' if selected['count'] >= 90 else 'C')
        result[arm] = dict(window=selected, grades=gated({**grades, 'dl': dl}))
    return result


def locate(bars):
    last = len(bars)-1
    closing, high, low = (np.array([r[k] for r in bars]) for k in ('Close', 'High', 'Low'))
    tails = []
    for i in range(last, max(90, last-100)-1, -1):
        upper, lower = np.quantile(high[i-90:i], .9), np.quantile(low[i-90:i], .1)
        width = max(upper-lower, 1e-8)
        for side, edge, direction in [('long', upper, 1), ('short', lower, -1)]:
            distance = direction * (closing[last]-edge) / width
            if last == i:
                tails.append((abs(distance), [i, side, float(edge), float(width)]))
            if direction*(closing[i]-edge) > 0 >= direction*(closing[i-1]-edge) and -.38 <= distance <= .55:
                return [i, side, float(edge), float(width)]
    return min(tails, key=lambda x:x[0])[1]


def opportunity(pred, arm, ds, origin):
    info = pred[arm]
    grades = {k+'_grade':v for k,v in info['grades'].items()}
    key = classify(grades)[0]
    i, side, edge, width = origin
    if i < len(ds['bars'])-1:
        distance = (ds['bars'][-1]['Close']-edge)*(1 if side=='long' else -1)/width
        if not -.38 <= distance <= .55:
            key = 'other'
        elif key == 'soon':
            key = 'week'
    return LABELS[key]


def run(source, study, out):
    manifest = read(study/'manifest.json')
    ds_by_id = read(source/'读图行情.json')
    scheduled = defaultdict(set)
    for cell in read(study/'full-visits-cells.json'):
        scheduled[cell['n']].add((cell['at'], cell['side']))
    profiles = {f.stem:read(f) for f in (study/'profiles-visits').glob('*.json')}
    old_events = read(study/'learned-events.json')
    for row in manifest:
        n = row['n']
        ds = validate_input(dict(dataset=ds_by_id[str(n)], sha256=row['sha']))
        record = old_events[str(n)]
        profile = profiles[record['profile']]
        assert record['input_sha']==row['sha'] and row['cluster'] not in profile['train_clusters']
        origins = {'old':record['event'], 'new':locate(ds['bars'])}
        query = scheduled[n] | {(i,side) for i,side,*_ in origins.values()}
        assessed = {f'{i}_{side}':entry(ds,i,side,profile) for i,side in sorted(query)}
        automatic = {}
        for location, origin in origins.items():
            item = assessed[f'{origin[0]}_{origin[1]}']
            automatic[location] = {arm:opportunity(item,arm,ds,origin) for arm in ('control','a','b')}
        save(out/'predictions'/f'{n:03}.json', dict(input_sha=row['sha'], scores=assessed,
                                                    origins=origins, horizons=automatic))
    score(study,out)


def score(study,out):
    manifest = read(study/'manifest.json')
    cells = read(study/'full-visits-cells.json')
    predictions = {r['n']:read(out/'predictions'/f"{r['n']:03}.json") for r in manifest}
    assert len(manifest)==182 and len(cells)==601
    old = LABELS['other']
    report = {}
    for loc in ('old','new'):
        for arm in ('control','a','b'):
            dims, strict, horizon, totals, groups = Counter(), Counter(), Counter(), Counter(), defaultdict(Counter)
            wrong_watch = missed_watch = located = 0
            for r in manifest:
                pred=predictions[r['n']]
                assert pred['input_sha']==r['sha']
                actual,predicted = r['group'],pred['horizons'][loc][arm]
                horizon[actual+' → '+predicted]+=1
                wrong_watch += actual==old and predicted!=old
                missed_watch += actual!=old and predicted==old
                groups[r['cluster']]['horizon_correct'] += actual==predicted
                groups[r['cluster']]['cases']+=1
            for c in cells:
                pred=predictions[c['n']]
                given=pred['scores'][f"{c['at']}_{c['side']}"]
                assert given['sha']==c['input_sha']
                is_right=given[arm]['grades'][c['dim']]==c['reference']
                right_clock=pred['origins'][loc][:2]==[c['at'],c['side']]
                dims[c['dim']]+=is_right
                strict[c['dim']]+=right_clock and is_right
                located+=right_clock
                totals[c['dim']]+=1
            hits=sum(v['horizon_correct'] for v in groups.values())
            report[f'{loc}_{arm}']=dict(horizon=hits, confusion=dict(horizon), given=sum(dims.values()),
                strict=sum(strict.values()),clock=located,dimensions=dict(dims),totals=dict(totals),
                false_watch=wrong_watch,missed_watch=missed_watch,by_source=groups)
    save(out/'score.json',report)
    for label,v in report.items():
        print(label,{k:v[k] for k in ('horizon','given','clock','strict','false_watch','missed_watch')},flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for arg in ('source','study','out'):
        parser.add_argument(arg,type=Path)
    args=parser.parse_args()
    run(args.source,args.study,args.out)
