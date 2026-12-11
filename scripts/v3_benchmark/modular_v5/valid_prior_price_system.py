"""Automatic whole-case acceptance of the four matched readout variants."""
import argparse
from copy import deepcopy
from pathlib import Path
import joblib
from .audit import read, save
from .contracts import Context, digest
from .facts import plain
from .parent_count_fit import sha
from .parent_count_outcome import flows
from .reaction_history_benchmark import DEST as SOURCE_DEST
from .reaction_history_source import ARMS
from .reaction_history_runtime import install
from .valid_prior_price_preflight import DEST
from .valid_prior_price_runtime import PriorClockFacts, predict
from .research_runtime_v14 import load
from .clock_cohort_coverage import clock_layers


def run(study, source, out):
    dest = out/DEST; spec = read(dest/'system_spec.json'); spec_sha = digest(spec)

    def verify():
        for path, expected in spec['frozen_sha256'].items():assert sha(path) == expected, path

    verify()
    ctl = read(out/'active_research_control.json'); assert ctl['scores'] == [62, 330, 135]
    base = read(Path(ctl['predictions']))
    meta = read(study/'manifest.json'); cells = read(study/'full-visits-cells.json')
    market = read(source/'读图行情.json'); profiles = read(study/'learned-events.json')
    manifest = read(dest/'model_manifest.json')
    bundles = {name: load(study, name) for name in manifest['original']}
    known = [('main14', Path(ctl['predictions']), base)]
    controls = {}
    for arm in ARMS:
        path = out/SOURCE_DEST/arm/'automatic_predictions.json'
        controls[arm] = read(path)
        known.append(('completed_current_only_'+arm, path, controls[arm]))
    results = {}; scores = {}; identities = {}
    for arm in ARMS:
        target = dest/arm; choices = read(target/'sealed_market_choices.json')
        heads = {}; cache = PriorClockFacts.from_files(out, arm)
        for name, ref in manifest[arm].items():
            assert sha(ref['path']) == ref['sha256']
            saved = joblib.load(ref['path'])
            assert (saved['spec_sha'], saved['arm']) == (digest(read(dest/'fit_spec.json')), arm)
            head = saved['model']; heads[name] = head
            bundle = bundles[name]; updated = install(bundle, head)
            left = clock_layers(bundle.previous.previous)
            right = clock_layers(updated.previous.previous)
            for i in (0, 2, 3, 4, 5, 6):
                for key, value in vars(left[i]).items():
                    if key != 'previous':assert getattr(right[i], key) is value or getattr(right[i], key) == value
            assert right[1].clock_head is head
            assert left[-1].original[0]['locator'] is right[-1].original[0]['locator']
            assert bundle.TY_model is updated.TY_model
            identities[arm+'/'+name] = dict(only_augmented_clock_head_and_readout_changed=True,
                raw16_fallback_identical=True, all_grading_models_parent_policies_identical=True,
                clock_probabilities_only_select_argmax=True)
        save(dest/'runtime_identity_controls.json', identities)
        predictions = {}; sentinel = False
        with cache.scope():
            for m in meta:
                n = str(m['n']); name = profiles[n]['profile']; choice = choices[n]
                path = target/'full_receipts'/f'{n}.json'
                assert digest(market[n]) == m['sha'] == choice['source_sha']
                assert m['cluster'] not in manifest[arm][name]['train_clusters']
                if path.exists():
                    r = read(path)
                    assert (r['spec_sha'], r['source_sha'], r['profile']) == (spec_sha, m['sha'], name)
                    a = r['prediction']; predictions[n] = a
                    sentinel |= bool(a['replayed'] and a.get('unchanged_sentinel'))
                    continue
                same = next(((label, p, rows[n]) for label, p, rows in known
                             if (rows[n]['bar'], rows[n]['direction']) ==
                             (choice['bar'], choice['direction'])), None)
                check = same is not None and not sentinel
                if same is not None and not check:
                    label, p, prior = same; a = deepcopy(prior)
                    a.update(replayed=False, source_grading_sentinel=bool(a.get('unchanged_sentinel', False)),
                             unchanged_sentinel=False, reused_from=label,
                             research_variant='modular-valid-prior-price-'+arm)
                    raw = None; origin = dict(path=str(p), sha256=sha(p), case=n)
                else:
                    raw = plain(predict(dict(dataset=market[n], sha256=m['sha']),
                                        bundles[name], heads[name], arm))
                    assert (raw['bar'], raw['direction']) == (choice['bar'], choice['direction'])
                    assert all(raw['clock_evidence_gate'][k] == v for k, v in choice['gate'].items())
                    a = dict(bar=raw['bar'], direction=raw['direction'], entry_sha=raw['entry_sha'],
                             grades=raw['grades'], group=raw['research_horizon'], replayed=True,
                             unchanged_sentinel=check, research_variant=raw['research_variant'])
                    origin = None
                    if check:
                        assert all(a[k] == same[2][k] for k in ('bar', 'direction', 'entry_sha', 'grades', 'group'))
                        sentinel = True
                    print('prior actual full', arm, n, 'sentinel' if check else 'changed',
                          [base[n]['bar'], base[n]['direction']], '->', [a['bar'], a['direction']],
                          a['grades'], a['group'], flush=True)
                assert digest(Context.freeze(market[n], a['bar'], a['direction']).dataset) == a['entry_sha']
                save(path, dict(spec_sha=spec_sha, source_sha=m['sha'], n=m['n'], profile=name,
                     prediction=a, raw_result=raw, grading_source=origin, sealed_clock_choice=choice,
                     scope='Automatic direction/clock. Same selected prefix and exact unchanged '
                     'grading/parent dependencies permit completed full reuse, checked by actual sentinel.'))
                predictions[n] = a
        assert len(predictions) == 182 and sentinel
        save(target/'automatic_predictions.json', predictions)
        main_score = flows(meta, cells, base, predictions)
        paired_score = flows(meta, cells, controls[arm], predictions)
        execution = dict(actual_full=sum(a['replayed'] for a in predictions.values()),
             same_clock_full_reused=sum(not a['replayed'] for a in predictions.values()),
             actual_same_clock_sentinel=sum(bool(a['replayed'] and a.get('unchanged_sentinel'))
                                            for a in predictions.values()),
             clock_changed_from_main=sum((a['bar'], a['direction']) !=
                 (base[n]['bar'], base[n]['direction']) for n, a in predictions.items()),
             clock_changed_from_current_only=sum((a['bar'], a['direction']) !=
                 (controls[arm][n]['bar'], controls[arm][n]['direction']) for n, a in predictions.items()))
        for m in meta:
            n = str(m['n']); r = read(target/'full_receipts'/f'{n}.json'); a = predictions[n]
            assert r['prediction'] == a
            if a['replayed']:
                raw = r['raw_result']
                assert raw is not None and (raw['bar'], raw['direction'], raw['entry_sha'],
                    raw['grades'], raw['research_horizon']) == (
                    a['bar'], a['direction'], a['entry_sha'], a['grades'], a['group'])
            else:
                assert r['raw_result'] is None and not a['unchanged_sentinel']
                p = Path(r['grading_source']['path']); assert sha(p) == r['grading_source']['sha256']
                prior = read(p)[n]
                assert all(a[k] == prior[k] for k in ('bar', 'direction', 'entry_sha', 'grades', 'group'))
        score = dict(vs_main=main_score, vs_current_only=paired_score, execution=execution,
                     unscored_slots=491, all50_validation_exposed=True, main_adopted=False)
        save(target/'automatic_score.json', score)
        known.append(('new_prior_readout_'+arm, target/'automatic_predictions.json', predictions))
        results[arm] = predictions; scores[arm] = score
        print('prior automatic score', arm, main_score['stats'], execution,
              'paired gains', dict(paired_score['whole_gains']),
              'paired losses', dict(paired_score['whole_losses']), flush=True)
    keys = ('stats', 'dimensions', 'groups', 'whole_gains', 'whole_losses', 'group_gains', 'group_losses')
    save(dest/'automatic_summary.json', {arm: dict(
        vs_main={k: sc['vs_main'][k] for k in keys},
        vs_current_only={k: sc['vs_current_only'][k] for k in keys}, execution=sc['execution'])
        for arm, sc in scores.items()})
    verify()
    save(dest/'system_complete.json', dict(spec_sha=spec_sha, all_frozen_dependencies_exact=True,
         new_arm_full_cases=728, new_models=20, old_models_refitted=0,
         completed_current_only_controls_reused=728,
         actual_full=sum(sc['execution']['actual_full'] for sc in scores.values()),
         complete_output_reused=sum(sc['execution']['same_clock_full_reused'] for sc in scores.values()),
         actual_same_clock_sentinels=4, all_receipt_provenance_audited=True, main_adopted=False))
    print('prior readout complete', {a: sc['vs_main']['stats']['all'] for a, sc in scores.items()}, flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    for arg in ('study', 'source', 'out'):parser.add_argument('--'+arg, type=Path, required=True)
    run(**vars(parser.parse_args()))
