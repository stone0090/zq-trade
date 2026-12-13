"""固定自动方向和启动组。反推整理末根，再正向检验候选收线。"""
from collections import Counter, defaultdict

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits

from 从整理末根逐次判断停止时点 import facts, fit, select
from 比较全收线候选 import quote_matrix
from 核验自动DL import Context, HERE, ROOT, STUDY, digest, read, save


def features(ds):
    clocks, matrix = quote_matrix(ds)
    lanes = matrix.reshape(2, -1, matrix.shape[1])
    # A candidate sees current OHLC and the preceding three bars.
    chunks = [lanes]
    for lag in (1, 2, 3):
        chunks.append(lanes[:, np.maximum(np.arange(lanes.shape[1]) - lag, 0), 1:])
    return {p: i for i, p in enumerate(clocks)}, np.concatenate(chunks, axis=2).reshape(len(clocks), -1)


def make_pick(base, rows, field):
    if next(r for r in rows if r['t'] == base)[field] == base:
        return base
    repeatable = [r['t'] for r in rows if r[field] == r['t']]
    return repeatable[0] if len(repeatable) == 1 else base


def main():
    meta = {m['n']: m for m in read(HERE/'正式180例清单.json')}
    raw = read(STUDY.parents[1]/'GT独立判图/20261120_全库复判/读图行情.json')
    base = read(HERE/'跨日无实体候选完整180例.json')
    reference = {r['n']: r for r in read(HERE/'全180例给定入口的DL逐级核验.json')['rows']}
    docs = read(ROOT/'当前定位覆盖与排序复核/sealed_market_choices.json')
    startdir = ROOT/'公共入口_启动首根与评估收线的独立可达性'
    starts = read(startdir/'全候选市场首根.json')
    ledger = {r['n']: r for r in read(startdir/'给定首根的收线与全池选择.json')['rows']
              if r['status'] == 'explicit_first_launch'}
    ends = {r['n']: r['end'] for r in read(ROOT/'DL整理数到启动前还是评估收线/冻结父窗右端与源外选择.json')['rows'] if r['n'] in meta}
    ends.update({int(k): v['end'] for k, v in read(HERE/'表外二十六例整理计数右端.json').items() if v['end'] is not None})
    folds = read(HERE/'全收线仅行情选择与训练来源.json')['evidence']
    x, idx, forward, delays, samples = {}, {}, {}, {}, {}
    for n, m in meta.items():
        k = str(n)
        ds = raw[k]
        assert digest(ds) == m['sha'] == docs[k]['market_sha'] == starts[k]['sha']
        assert digest(docs[k]['coords']) == starts[k]['coords_sha']
        idx[n], x[n] = features(ds)
        t, s, sha = reference[n]['target']
        assert digest(Context.freeze(ds, t, s).dataset) == sha
        if n in ends:
            e = ends[n]
            forward[n] = facts(ds['bars'], e, s)
            delays[n] = t-e
            samples[n] = x[n][idx[n][t, s]]
    models, out = {}, {}
    for n, m in meta.items():
        k = str(n)
        ds, p = raw[k], base[k]
        t, s = p['bar'], p['direction']
        assert digest(Context.freeze(ds, t, s).dataset) == p['entry_sha']
        training = tuple(j for j in folds[k]['training'] if j in ends)
        assert all(meta[j]['split'] == 'development' and meta[j]['symbol'] != m['symbol']
                   and meta[j]['cluster'] != m['cluster'] for j in training)
        if training not in models:
            reverse = make_pipeline(StandardScaler(), LogisticRegression(max_iter=2000))
            reverse.fit(np.stack([samples[j] for j in training]), [delays[j] for j in training])
            models[training] = reverse, fit(training, forward, delays, '首次停止')
        reverse, stop = models[training]
        d, origins = docs[k], starts[k]['start']
        coords = [tuple(c[:2]) for c in d['coords']]
        origin = origins[coords.index((t, s))]
        ts = sorted({at for (at, side), first in zip(coords, origins) if side == s and first == origin})
        pred = reverse.predict(x[n][[idx[n][at, s] for at in ts]])
        stopped, rows = {}, []
        for at, delay in zip(ts, pred):
            e = int(at-delay)
            assert min(e, origin-1) >= 90
            for endpoint in (e, origin-1):
                if endpoint not in stopped:
                    stopped[endpoint] = endpoint + select(facts(ds['bars'], endpoint, s), stop, '首次停止')
            rows.append(dict(t=at, reverse_end=e, reverse_stop=stopped[e], machine_stop=stopped[origin-1]))
        picks = {}
        for field in ('machine_stop', 'reverse_stop'):
            at = make_pick(t, rows, field)
            picks[field] = [at, s, digest(Context.freeze(ds, at, s).dataset)]
        out[k] = dict(training=training, base=[t, s, p['entry_sha']], machine_first=origin, rows=rows, picks=picks)
    save('同启动组反推末根的独立市场选择.json', out)

    counts, changes, records = defaultdict(Counter), defaultdict(list), {}
    for n, m in meta.items():
        k = str(n)
        z, ref, d = out[k], reference[n], docs[k]
        target = ref['target']
        t, s = target[:2]
        current = z['base'] == target
        old = current and ref['grade_hit']
        coords = [c[:2] for c in d['coords']]
        origin = starts[k]['start'][coords.index([t, s])] if [t, s] in coords else None
        explicit = ledger.get(n)
        rec = dict(split=m['split'], target=target, old_clock=current, old_dl=old, given_grade=ref['grade_hit'],
                   target_market_first=origin, base_first=z['machine_first'], end=ends.get(n))
        counts_here = dict(n=1, entry=current, old_dl=old, given_grade=ref['grade_hit'],
                           wrong_side=z['base'][1]!=s, grade_miss_on_aligned=current and not old)
        if n in ends:
            rev = models[tuple(z['training'])][0]
            guess = t - int(rev.predict(samples[n][None])[0])
            counts_here.update(has_end=1, reverse_given=guess==ends[n], one_given=t-1==ends[n],
                               target_in_pool=origin is not None, machine_given=origin is not None and origin-1==ends[n])
            rec['given_reverse_end'] = guess
        if explicit:
            matched = explicit['ref'] == [t, s]
            counts_here.update(explicit=1, explicit_dl_clock=matched)
            rec['explicit'] = dict(matches_dl_reference=matched, first=explicit['reference_launch'][0])
            if matched:
                first = explicit['reference_launch'][0]
                episode = z['machine_first']==first and z['base'][1]==s
                counts_here.update(first_at_target=origin==first, current_episode=episode,
                                   current_clock_explicit=current, current_dl_explicit=old)
        for arm, pt in z['picks'].items():
            aligned = pt == target
            hit = aligned and ref['grade_hit']
            counts_here.update({arm+'_changed': pt!=z['base'], arm+'_entry': aligned, arm+'_dl': hit})
            if hit != old:
                changes[arm+'/'+m['split']+('/新增' if hit else '/退步')].append(n)
        for split in ('all', m['split']):
            counts[split].update(counts_here)
        records[k]=rec
    assert counts['all']['n']==180 and counts['all']['has_end']==179 and counts['all']['old_dl']==133
    save('反推末根的条件成绩与逐例DL得失.json', dict(counts=counts, changes=changes, cases=records))
    for k,v in counts.items(): print(k, dict(v))
    print(dict(changes))


if __name__ == '__main__':
    with threadpool_limits(limits=2):
        main()
