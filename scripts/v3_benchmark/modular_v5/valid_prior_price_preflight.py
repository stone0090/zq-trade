"""Reuse sealed source/event facts; compare readout coverage before any fitting."""
import argparse
from collections import Counter, defaultdict
from pathlib import Path
from .audit import read, save
from .contracts import Context, digest
from .parent_count_fit import sha
from .reaction_history_benchmark import DEST as SOURCE_DEST
from .reaction_history_source import ARMS
from .valid_prior_price_readout import assess

DEST = '当前缺证时继承仍有效对象'


def run(study, source, out):
    dest = out/DEST
    spec = read(dest/'market_spec.json')
    spec_sha = digest(spec)

    def verify():
        for path, expected in spec['frozen_sha256'].items():
            assert sha(path) == expected, path

    verify()
    meta = read(study/'manifest.json')
    market = read(source/'读图行情.json')
    results = {}
    for m in meta:
        n = str(m['n'])
        original_path = out/SOURCE_DEST/'source_facts'/f'{m["n"]:03}.json'
        target = dest/'market_readouts'/original_path.name
        if target.exists():
            r = read(target)
            assert (r['spec_sha'], r['source_receipt_sha'], r['market_sha']) == (
                spec_sha, sha(original_path), m['sha'])
            results[n] = r
            continue
        source_receipt = read(original_path)
        ds = market[n]
        assert digest(ds) == source_receipt['market_sha'] == m['sha']
        records = []
        for point in source_receipt['records']:
            ctx = Context.freeze(ds, point['at'], point['side'])
            assert digest(ctx.dataset) == point['input_sha']
            values = {}
            for arm in ARMS:
                current = point['source']['arms'][arm]['observation']
                r = assess(ctx, current, point['events'][arm], 'current_or_valid_prior')
                if current['facts']['value'] is not None:
                    assert r.facts['origin'] == 'current'
                    assert r.facts['value'] == current['facts']['value']
                if r.facts['origin'] == 'valid_prior_binding':
                    assert current['facts']['value'] is None
                    assert r.facts['selection']['binding_at'] < ctx.at
                values[arm] = dict(current_only=current['facts']['value'],
                                   current_or_valid_prior=r.facts['value'],
                                   origin=r.facts['origin'],
                                   selection=r.facts['selection'],
                                   eligible_prior_objects=r.facts.get('eligible_prior_objects', 0))
            records.append(dict(at=ctx.at, side=ctx.side, input_sha=point['input_sha'],
                                readouts=values))
        r = dict(spec_sha=spec_sha, source_receipt_sha=sha(original_path),
                 market_sha=m['sha'], coords=source_receipt['coords'], records=records)
        save(target, r)
        results[n] = r
        print('prior readout', n, len(records), flush=True)
    counts = defaultdict(Counter)
    for m in meta:
        for r in results[str(m['n'])]['records']:
            for arm, v in r['readouts'].items():
                prior = v['origin'] == 'valid_prior_binding'
                delta = dict(points=1, current_observed=v['current_only'] is not None,
                             new_observed=v['current_or_valid_prior'] is not None,
                             inherited=prior,
                             changed_observed_current=v['current_only'] is not None and
                             v['current_only'] != v['current_or_valid_prior'],
                             gap_without_actual_contact=prior and
                             v['selection']['first_range_contact'] is None)
                for scope in ('all', m['split']):
                    counts[arm+'/'+scope].update(delta)
    for arm in ARMS:
        assert counts[arm+'/all']['points'] == 15001
        assert counts[arm+'/all']['changed_observed_current'] == 0
    # No reference clock, parent or grade has been opened by this runner yet.
    save(dest/'market_readouts_sealed.json', dict(spec_sha=spec_sha, counts=counts,
         readouts_sha256={str(dest/'market_readouts'/f'{m["n"]:03}.json'):
                         sha(dest/'market_readouts'/f'{m["n"]:03}.json') for m in meta},
         new_event_counters=0, source_measurements_replayed=0, new_models=0,
         new_automatic_predictions=0, current_observed_values_all_exact=True,
         scope='Market readout seal before scorer; coverage is not accuracy.'))
    cells = read(study/'full-visits-cells.json')
    control = read(out/'active_research_control.json')
    base = read(Path(control['predictions']))
    coverage = defaultdict(Counter)
    details = []
    for m in meta:
        n = str(m['n'])
        refs = [c for c in cells if c['n'] == m['n']]
        clocks = set((c['at'], c['side']) for c in refs)
        target = next(iter(clocks)) if len(clocks) == 1 else None
        point = next((r for r in results[n]['records']
                      if (r['at'], r['side']) == target), None)
        aligned = all((base[n]['bar'], base[n]['direction']) == c for c in clocks)
        for arm in ARMS:
            v = None if point is None else point['readouts'][arm]
            row = dict(cases=1, coherent=len(clocks) == 1, target_in_pool=point is not None,
                       current_observed=v is not None and v['current_only'] is not None,
                       new_observed=v is not None and v['current_or_valid_prior'] is not None,
                       inherited=v is not None and v['origin'] == 'valid_prior_binding')
            for scope in ('all', m['split'], m['split']+('/aligned' if aligned else '/not_aligned')):
                coverage[arm+'/'+scope].update(row)
            if v is not None and v['origin'] == 'valid_prior_binding':
                details.append(dict(n=m['n'], split=m['split'], arm=arm,
                                    reference_clock=target, current_main_aligned=aligned,
                                    readout=v))
    verify()
    save(dest/'reference_readout_coverage.json', dict(stats=coverage, inherited_details=details,
         scope='Scorer after market seal. All50 validation exposed; no new accuracy/adoption.'))
    save(dest/'preflight_complete.json', dict(spec_sha=spec_sha,
         all_frozen_dependencies_exact=True, points_per_source_arm=15001,
         source_arms=4, current_observed_values_all_exact=True,
         new_event_counters=0, source_measurements_replayed=0, new_models=0,
         new_automatic_predictions=0, main_adopted=False))
    print('prior readout counts', dict(counts), 'reference', dict(coverage), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    for arg in ('study', 'source', 'out'):
        parser.add_argument('--'+arg, type=Path, required=True)
    run(**vars(parser.parse_args()))
