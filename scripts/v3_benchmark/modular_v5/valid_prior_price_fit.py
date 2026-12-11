"""Matched readout-only clock fits; completed current-only heads never refit."""
import argparse
import time
from pathlib import Path
import joblib
import numpy as np
from sklearn.base import clone
from .audit import read, save
from .contracts import digest
from .parent_count_fit import sha
from .clock_body_benchmark import stable
from .clock_measured_gate import choose
from .clock_cohort_coverage import clock_layers
from .research_runtime_v14 import load
from .reaction_history_benchmark import DEST as SOURCE_DEST
from .reaction_history_source import ARMS
from .valid_prior_price_preflight import DEST
from .valid_prior_price_runtime import PriorClockFacts


def run(study, source, out):
    dest = out/DEST
    spec = read(dest/'fit_spec.json'); spec_sha = digest(spec)

    def verify():
        for path, expected in spec['frozen_sha256'].items():assert sha(path) == expected, path

    verify()
    assert read(dest/'preflight_complete.json')['current_observed_values_all_exact']
    meta = read(study/'manifest.json'); by = {m['n']: m for m in meta}
    market = read(source/'读图行情.json'); profiles = read(study/'learned-events.json')
    design = read(out/'入口连续外收单特征/training_designs.json')
    old_design = read(out/'入口几何反应价距离_单位化并列/training_designs.json')
    family_design = read(out/SOURCE_DEST/'training_designs.json')
    controls = read(out/SOURCE_DEST/'model_manifest.json')
    bundles = {name: load(study, name) for name in design}
    manifest = {}; fitted = {}; training = {}; choices = {}; diagnostics = {}
    for arm in ARMS:
        cache = PriorClockFacts.from_files(out, arm)
        matrices = {}; heads = {}; old_heads = {}; manifest[arm] = {}
        current_choices = read(out/SOURCE_DEST/arm/'sealed_market_choices.json')
        for m in meta:
            ds = market[str(m['n'])]; row = cache.rows[m['sha']]
            Z = cache.enrich(ds, row['coords'], row['original16'])
            current = np.column_stack((row['original16'], row['current_only_extra']))
            assert Z.shape == current.shape == (len(row['coords']), 17)
            np.testing.assert_array_equal(Z[:, :16], current[:, :16])
            present = np.isfinite(current[:, 16])
            np.testing.assert_array_equal(Z[present, 16], current[present, 16])
            matrices[str(m['n'])] = (row['coords'], current, Z)
        for name, rows in design.items():
            ref = controls[arm][name]; assert sha(ref['path']) == ref['sha256']
            old = joblib.load(ref['path'])['model']; old_heads[name] = old
            assert old.n_features_in_ == 17 and old.n_iter_ == 65
            XX = []; current_XX = []; y = []; w = []
            for r in rows:
                m = by[r['n']]
                assert m['split'] == 'development' and m['cluster'] == r['source']
                assert m['cluster'] in ref['train_clusters'] and m['sha'] == r['input_sha']
                coords, current, new = matrices[str(r['n'])]
                assert coords == r['coords']
                XX.extend(new); current_XX.extend(current)
                y.extend(r['targets']); w.extend(r['weights'])
            X = np.asarray(XX); current = np.asarray(current_XX)
            order = [r['n'] for r in rows]
            expected_current = (old_design[name]['new17_sha'] if arm == 'original'
                                else family_design[arm+'/'+name]['X17_sha'])
            assert digest(stable(current)) == expected_current
            assert (order, digest(y), digest(w)) == (
                old_design[name]['original_training_order'],
                old_design[name]['targets_sha'], old_design[name]['sample_weights_sha'])
            np.testing.assert_array_equal(X[:, :16], current[:, :16])
            changes = np.isnan(current[:, 16]) & np.isfinite(X[:, 16])
            np.testing.assert_array_equal(X[~changes], current[~changes])
            path = dest/arm/'models'/f'{name}.joblib'
            if path.exists():
                saved = joblib.load(path)
                assert (saved['spec_sha'], saved['arm']) == (spec_sha, arm)
                head = saved['model']
            else:
                start = time.perf_counter()
                head = clone(old).fit(X, y, sample_weight=w)
                saved = dict(model=head, arm=arm, spec_sha=spec_sha,
                             train_clusters=ref['train_clusters'],
                             readout='current_or_valid_prior_bound_distance17_v1',
                             fit_seconds=time.perf_counter()-start)
                path.parent.mkdir(parents=True, exist_ok=True)
                temporary = path.with_suffix('.tmp'); joblib.dump(saved, temporary); temporary.replace(path)
            assert head.get_params() == old.get_params() and head.n_features_in_ == 17
            assert head.n_iter_ == 65
            np.testing.assert_array_equal(head.classes_, old.classes_)
            heads[name] = head
            manifest[arm][name] = dict(path=str(path), sha256=sha(path),
                                      train_clusters=ref['train_clusters'])
            fitted[arm+'/'+name] = dict(cases=len(rows), rows=len(y),
                old16_bit_exact=True, current_observed_values_bit_exact=True,
                only_missing_rows_filled=int(changes.sum()), same_y_weights_order=True,
                same65_iteration_parameters=True, old_model_refitted=False,
                fit_seconds=saved['fit_seconds'])
            training[arm+'/'+name] = dict(new17_sha=digest(stable(X)),
                current_only17_sha=expected_current, targets_sha=digest(y),
                weights_sha=digest(w), case_order=order)
            save(dest/'model_manifest.json', manifest)
            save(dest/'fit_verification.json', fitted)
            save(dest/'training_designs.json', training)
            print('prior distance fit', arm, name, 'changed', int(changes.sum()), flush=True)
        selected = {}; baseline_matched = 0
        for m in meta:
            n = str(m['n']); name = profiles[n]['profile']
            assert m['cluster'] not in manifest[arm][name]['train_clusters']
            coords, current, new = matrices[n]
            old16 = clock_layers(bundles[name].previous.previous)[-1].original[0]['locator']
            raw_prob = old16.predict_proba(current[:, :16])
            prior_gate = choose(raw_prob, old_heads[name].predict_proba(current), current[:, 16])
            old_choice = current_choices[n]
            assert list(coords[prior_gate['index']][:2]) == [old_choice['bar'], old_choice['direction']]
            assert all(prior_gate[k] == old_choice['gate'][k] for k in prior_gate)
            baseline_matched += 1
            gate = choose(raw_prob, heads[name].predict_proba(new), new[:, 16])
            selected[n] = dict(source_sha=m['sha'], profile=name,
                bar=coords[gate['index']][0], direction=coords[gate['index']][1], gate=gate,
                scope='Automatic same pool/fallback/gate; missing-only prior-object readout17.')
        choices[arm] = selected
        save(dest/arm/'sealed_market_choices.json', selected)
        save(dest/arm/'current_only_control_verification.json', dict(
            cases=182, exact_completed_current_only_clock_matches=baseline_matched,
            control_models_refitted=False, full_control_replayed=False))
    # All market choices are committed before opening scorer references.
    save(dest/'all_market_choices_sealed.json', dict(arms=list(ARMS), cases_per_arm=182,
         new_models=20, old_models_refitted=0, original16_fallback_identical=True))
    cells = read(study/'full-visits-cells.json')
    main = read(Path(read(out/'active_research_control.json')['predictions']))
    for arm in ARMS:
        paired = read(out/SOURCE_DEST/arm/'automatic_predictions.json')
        records = []
        for m in meta:
            n = str(m['n']); new = choices[arm][n]
            clocks = [(c['at'], c['side']) for c in cells if c['n'] == m['n']]
            now = (new['bar'], new['direction']); before = (paired[n]['bar'], paired[n]['direction'])
            records.append(dict(n=m['n'], split=m['split'], new=list(now),
                current_only=list(before), main=[main[n]['bar'], main[n]['direction']],
                new_aligned=all(now == c for c in clocks),
                current_only_aligned=all(before == c for c in clocks),
                main_aligned=all((main[n]['bar'], main[n]['direction']) == c for c in clocks)))
        summary = {}
        for scope in ('all', 'development', 'validation'):
            rs = [r for r in records if scope == 'all' or r['split'] == scope]
            summary[scope] = dict(cases=len(rs), new_clock=sum(r['new_aligned'] for r in rs),
                current_only_clock=sum(r['current_only_aligned'] for r in rs),
                main_clock=sum(r['main_aligned'] for r in rs),
                gain_over_current_only=[r['n'] for r in rs if r['new_aligned'] and not r['current_only_aligned']],
                loss_from_current_only=[r['n'] for r in rs if r['current_only_aligned'] and not r['new_aligned']],
                changed_from_current_only=[r['n'] for r in rs if r['new'] != r['current_only']])
        diagnostics[arm] = summary
        save(dest/arm/'clock_diagnostic.json', dict(stats=summary, records=records,
                                                  full_automatic_required=True))
    verify()
    save(dest/'clock_diagnostic_summary.json', diagnostics)
    save(dest/'fit_complete.json', dict(spec_sha=spec_sha, all_dependencies_exact=True,
         new_models=20, old_models_refitted=0, current_only_control_clocks_exact=728,
         market_choices_sealed=728, full_automatic_required=True))
    print('prior clock diagnostics', diagnostics, flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    for arg in ('study', 'source', 'out'):parser.add_argument('--'+arg, type=Path, required=True)
    run(**vars(parser.parse_args()))
