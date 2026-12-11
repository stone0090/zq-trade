"""Audit one fixed observation-path run against chart, call and annotation fingerprints."""
import argparse
import re
from collections import Counter, defaultdict
from pathlib import Path

from evaluate_v3_frozen import fingerprint, read, save
from v3_entry_events import gated


def run(study, source, trial):
    manifest = read(study / 'manifest.json')
    market = read(source / '读图行情.json')
    cells = read(study / 'full-visits-cells.json')
    predictions = read(trial / '入口至末根回放/report.json')['predictions']
    by_case = {r['n']: r for r in predictions}
    assert len(by_case) == len(predictions) == len(manifest) == 182 and len(cells) == 601
    hard = {int(n) for n in re.findall(r'^\| (\d{3}) \[', (study / '机会分档难例27条.md').read_text(), re.M)}
    assert len(hard) == 27
    training = {path.stem: set(read(path)['train_clusters']) for path in (study/'profiles-visits').glob('*.json')}
    cohorts, mistakes, by_dimension = defaultdict(Counter), defaultdict(Counter), defaultdict(Counter)
    cases = []
    for r in manifest:
        n = r['n']
        p = by_case[n]
        base = read(trial / f'修正后配对/predictions/{n:03}.json')
        v3 = read(study / f'baseline/{n:03}.json')
        obs = base['origins']['old'][:2]
        assert fingerprint(market[str(n)]) == r['sha'] == p['sha'] == base['input_sha'] == v3['input_sha']
        assert fingerprint(read(source / f'{n:03}_逐维精读.json')) == r['annotation_sha']
        assert r['cluster'] not in training[p['profile']]
        actual, candidate, old = r['group'], p['outputs']['guarded'], v3['horizon']
        watch = '近两周没机会'
        counts = Counter(cases=1, exact=int(actual == candidate), v3_exact=int(actual == old),
                         rescued=int(candidate == actual != old), lost=int(old == actual != candidate),
                         false_watch=int(candidate != watch == actual), missed_watch=int(candidate == watch != actual))
        item = []
        for c in [c for c in cells if c['n'] == n]:
            d = c['dim']
            ref = c['reference']
            entry = base['scores'][f"{c['at']}_{c['side']}"]
            prefix = market[str(n)]['bars'][:c['at']+1]
            assert fingerprint({**market[str(n)], 'bars':prefix,'cutoff':prefix[-1]['time']}) == c['input_sha'] == entry['sha']
            g = entry['control']['grades']
            assert gated(entry['raw']) == g and g[d] == c['candidate']
            timed = obs == [c['at'], c['side']]
            if g[d] != ref:
                cause = '前置否决掩盖正确原判' if entry['raw'][d] == ref else (
                    '前置否决且原判也错' if g[d] == '不适用' else '本维原判错')
                mistakes[d][cause] += 1
            for counter in (counts, by_dimension[d]):
                counter.update(dict(cells=1,given=int(g[d]==ref),located=int(timed),strict=int(timed and g[d]==ref)))
            item.append(dict(dim=d,at=c['at'],side=c['side'],sha=c['input_sha'],ref=ref,candidate=g[d],raw=entry['raw'][d]))
        for cohort in ('all',r['split'],'cluster_'+r['cluster'],*(['hard'] if n in hard else [])):
            cohorts[cohort].update(counts)
        cases.append(dict(n=n,symbol=r['symbol'],sha=r['sha'],annotation_sha=r['annotation_sha'],profile=p['profile'],
                          auto_entry=obs,v3=old,output=candidate,reference=actual,cells=item))
    save(trial/'末端组合验核.json',dict(cohorts=cohorts,dimensions=by_dimension,errors=mistakes,cases=cases))
    print(cohorts['all'],cohorts['hard'],dict(mistakes))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    for key in ('study','source','trial'):
        parser.add_argument(key,type=Path)
    args = parser.parse_args()
    run(args.study,args.source,args.trial)
