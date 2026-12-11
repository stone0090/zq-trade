"""Replay alternate event clocks with the same locked grade and horizon models."""
import argparse
from collections import Counter, defaultdict
from pathlib import Path

import joblib
import numpy as np

from evaluate_v3_frozen import LABELS, fingerprint, read, save
from v5_conditional_market_replay import infer
from v5_event_clock_detail import event_views


class ClockView:
    def __init__(self, original, probabilities):
        self.original = original
        self.probabilities = probabilities

    def predict_proba(self, market_features):
        np.testing.assert_array_equal(market_features, self.original)
        return self.probabilities


def run(study, source, trial):
    folder = trial / '整理中断与承接/原始行情分档回放'
    markets = read(source / '读图行情.json')
    cases = read(study / 'manifest.json')
    prior = {r['n']: r for r in read(folder / '三种定位逐例实跑.json') if r['arm'] == 'previous'}
    assert len(cases) == len(prior) == 182
    bundles = {}
    for path in (trial / '前置修正组合回放').glob('*.joblib'):
        profile = path.stem
        base = joblib.load(path)
        stages = joblib.load(folder / f'{profile}.joblib')
        assert set(base['train_clusters']) == set(stages['train_clusters'])
        guard = joblib.load(trial / f'DL九十根单路回放/{profile}.joblib')
        clocks = {mode: joblib.load(folder / f'{mode}_detail_{profile}.joblib')
                  for mode in ('entry', 'retrieval')}
        bundles[profile] = base, guard, stages, clocks

    records = []
    for case in cases:
        n = case['n']
        original = prior[n]
        market = markets[str(n)]
        assert fingerprint(market) == original['source_sha'] == case['sha']
        snapshot = dict(dataset=market, sha256=case['sha'])
        base, guard, stages, clocks = bundles[original['profile']]
        assert case['cluster'] not in base['train_clusters']
        keys, views = event_views(market)
        prior_coord = tuple(keys[base['locator'].predict_proba(views['old'])[:, 1].argmax()][:2])
        assert prior_coord == (original['bar'], original['direction'])
        cache = {prior_coord: original}
        for mode, clock in clocks.items():
            probabilities = clock.predict_proba(views[mode])
            coord = tuple(keys[probabilities[:, 1].argmax()][:2])
            reused = coord in cache
            if not reused:
                adapted = dict(base, locator=ClockView(views['old'], probabilities))
                current = infer(snapshot, adapted, guard, stages)
                assert coord == (current['bar'], current['direction'])
                cache[coord] = current
            records.append(dict(cache[coord], n=n, arm=mode, profile=original['profile'],
                                reused_same_result=reused))
    save(folder / '分步启动逐例回放.json', records)

    references = defaultdict(list)
    for cell in read(study / 'full-visits-cells.json'):
        references[cell['n']].append(cell)
    groups = {m['n']: m for m in cases}
    hard = {m['n'] for m in read(trial / '完整性与分层.json')['cases'] if m['hard']}
    stats = defaultdict(Counter)
    for r in [*prior.values(), *records]:
        n = r['n']
        meta = groups[n]
        predicted, target = r['research_horizon'], meta['group']
        same = [c for c in references[n] if (r['bar'], r['direction']) == (c['at'], c['side'])]
        for scope in ['all', meta['split']] + (['hard'] if n in hard else []):
            stats[r['arm'] + '/' + scope].update(
                cases=1, exact=int(predicted == target), located=len(same),
                strict=sum(c['reference'] == r['grades'][c['dim']] for c in same),
                missed=int(predicted == LABELS['other'] != target),
                false=int(target == LABELS['other'] != predicted))
    assert [stats['previous/all'][k] for k in ('exact', 'strict', 'missed', 'false')] == [126, 304, 45, 4]
    save(folder / '分步启动全库统计.json', stats)
    for key, values in stats.items():
        print(key, dict(values))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    for name in ('study', 'source', 'trial'):
        parser.add_argument(name, type=Path)
    run(**vars(parser.parse_args()))
