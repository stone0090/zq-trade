"""Score frozen independent chart readings, with inference and labels kept separate."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from core.teacher_v3 import fingerprint, validate_input
from core.teacher_v3_runtime import analyze
from web.services.opportunity_horizon import LABELS, classify


def read(path):
    return json.loads(path.read_text())


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    staged = path.with_suffix('.tmp')
    staged.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False))
    staged.replace(path)


def prepare(source, out):
    bindings = read(source / '绑定.json')
    historical = read(source / '写前快照.json')
    datasets = read(source / '读图行情.json')
    parents = {}

    def root(key):
        while parents.setdefault(key, key) != key:
            key = parents[key]
        return key

    clusters = {}
    for b in bindings:
        keys = ['symbol/' + b['symbol'], 'sha/' + b['sha']]
        keys += ['meeting/' + tag for tag in historical[b['id']]['tags']
                 if tag.startswith(('日会 ', '周会 ')) or tag == '历史导入']
        clusters[b['id']] = keys
        for key in keys[1:]:
            parents[root(key)] = root(keys[0])
    components = {}
    for keys in clusters.values():
        components.setdefault(root(keys[0]), set()).update(keys)
    manifest = []
    for b in bindings:
        n = b['n']
        frozen = {'dataset': datasets[str(n)], 'sha256': b['sha']}
        validate_input(frozen)
        review = read(source / f'{n:03}_逐维精读.json')
        assert review['group'] in LABELS.values() and review['n'] == n
        cluster = fingerprint(sorted(components[root(clusters[b['id']][0])]))
        manifest.append(dict(n=n, id=b['id'], symbol=b['symbol'], sha=b['sha'],
                             group=review['group'], annotation_sha=fingerprint(review),
                             cluster=cluster, split='validation' if int(cluster[:8],16)%4 == 0 else 'development'))
    assert len({r['id'] for r in manifest}) == len(bindings)
    dest = out / 'manifest.json'
    if dest.exists() and read(dest) != manifest:
        raise ValueError('Benchmark changed; choose a fresh output directory')
    save(dest, manifest)


def baseline(source, out):
    from web.services.gt_rule_versions import installed_spec
    spec = installed_spec(ROOT, 'V3')['sha256']
    datasets = read(source / '读图行情.json')
    for r in read(out / 'manifest.json'):
        path = out / 'baseline' / f"{r['n']:03}.json"
        if path.exists():
            old = read(path)
            if old['engine_sha'] != spec or old['input_sha'] != r['sha']:
                raise ValueError('Frozen input or engine changed')
            continue
        result = analyze({'dataset': datasets[str(r['n'])], 'sha256': r['sha']})
        horizon, reason = classify(result['grades'], result.get('components'))
        save(path, dict(engine_sha=spec, input_sha=r['sha'], horizon=LABELS[horizon],
                        reason=reason, grades=result['grades'], direction=result['direction'],
                        main=result['structure']['main'], rear=result['structure']['rear']))


def scores(rows):
    counts = Counter(r['group'] for r in rows)
    hits = Counter(r['group'] for r in rows if r['prediction'] == r['group'])
    observed = {k: [hits[k], counts[k]] for k in LABELS.values() if counts[k]}
    return dict(correct=sum(hits.values()), total=len(rows), by_group=observed,
                mean_recall=sum(h/n for h,n in observed.values())/len(observed) if observed else None)


def report(out, arm):
    rows = []
    for r in read(out / 'manifest.json'):
        saved = read(out / arm / f"{r['n']:03}.json")
        assert saved['input_sha'] == r['sha']
        rows.append(dict(**r, prediction=saved['horizon']))
    result = {key: scores(group) for key,group in [
        ('all', rows), *[(split, [r for r in rows if r['split']==split])
                         for split in ('development', 'validation')]]}
    save(out / (arm + '-scores.json'), result)
    print(json.dumps(result, ensure_ascii=False))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=['prepare','baseline','report'])
    parser.add_argument('source', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--arm', default='baseline')
    args = parser.parse_args()
    if args.stage == 'prepare':
        prepare(args.source, args.output)
    elif args.stage == 'baseline':
        baseline(args.source, args.output)
    else:
        report(args.output, args.arm)
