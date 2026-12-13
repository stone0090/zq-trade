"""Audit saved receipts and evidence coverage. Does not replay or train any model."""
import argparse
from collections import Counter, defaultdict
from pathlib import Path
import json
import re
from .contracts import DIMS, score_case, digest


def read(path):
    return json.loads(path.read_text())


def model_spec_digest(path, spec=None):
    from core.rating_engine.manifest import source_json_digest

    return source_json_digest(path) or digest(read(path) if spec is None else spec)


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    staged=path.with_suffix('.tmp')
    staged.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + '\n')
    staged.replace(path)


def run(study, source, out):
    out.mkdir(parents=True, exist_ok=True)
    trial = study / 'V5/连续性核验'
    manifest = read(study / 'manifest.json')
    cells = read(study / 'full-visits-cells.json')
    by = {m['n']: m for m in manifest}
    indexed = defaultdict(list)
    for c in cells:
        indexed[c['n']].append(c)
    base = read(trial / '父结构独立退离与前置否决/单路全库行情推理.json')
    given = {r['n']: r['values'] for r in read(trial / '父结构独立退离与前置否决/单路及给定入口计分.json')['details']}
    candidate = read(trial / 'LK同父窗末次回撤/自动入口结果.json')
    markets = read(source/'读图行情.json')
    profiles = read(study/'learned-events.json')
    checked = Counter()
    for m in manifest:
        n=m['n']; ds=markets[str(n)]
        assert digest(ds) == m['sha'] == base[str(n)]['source_sha']
        assert digest(read(source/f'{n:03}_逐维精读.json')) == m['annotation_sha']
        train=read(study/'profiles-visits'/f"{profiles[str(n)]['profile']}.json")['train_clusters']
        assert m['cluster'] not in train
        bars=ds['bars'][:base[str(n)]['bar']+1]
        assert digest({**ds,'bars':bars,'cutoff':bars[-1]['time']}) == base[str(n)]['entry_sha']
        for c in indexed[n]:
            bars=ds['bars'][:c['at']+1]
            assert digest({**ds,'bars':bars,'cutoff':bars[-1]['time']}) == c['input_sha']
            checked['reference_prefixes']+=1
        checked.update(markets=1, annotations=1, source_disjoint_assignments=1, automatic_prefixes=1)
    totals = defaultdict(Counter)
    dimension = defaultdict(Counter)
    errors, changes = [], []
    refs = Counter(c['dim'] for c in cells)
    for m in manifest:
        n = m['n']; b = base[str(n)]; a = candidate[str(n)]; cs = indexed[n]
        old, new = score_case(b, cs), score_case(a, cs)
        hits = {c['dim']: given[n][f"{c['at']}_{c['side']}"][c['dim']] == c['reference'] for c in cs}
        location = [(b['bar'], b['direction']) == (c['at'], c['side']) for c in cs]
        for scope in ('all', m['split']):
            z = totals[scope]
            z.update(cases=1, cells=len(cs), auto_exact=old['exact'], auto_flat=old['correct'],
                     auto_group=b['research_horizon'] == m['group'], given_context_exact=all(hits.values()),
                     given_context_flat=sum(hits.values()), all_reference_clocks_matched=all(location),
                     perfect_grades_at_current_clock_exact=all(location),
                     lk_candidate_exact=new['exact'], lk_candidate_flat=new['correct'],
                     lk_candidate_group=a['group'] == m['group'],
                     lk_gain=new['exact'] and not old['exact'], lk_loss=old['exact'] and not new['exact'])
        grade_wrong, clock_wrong = [], []
        for c in cs:
            d = c['dim']; clock = (b['bar'], b['direction']) == (c['at'], c['side'])
            value = given[n][f"{c['at']}_{c['side']}"][d]
            for scope in ('all', m['split']):
                dimension[scope + '/' + d].update(total=1, auto_correct=old['hits'][d],
                    given_context_correct=hits[d], clock_matched=clock,
                    same_clock_grade_error=clock and not old['hits'][d],
                    reference_grade_error=not hits[d])
            if not hits[d]: grade_wrong.append(d)
            if not clock: clock_wrong.append(d)
        errors.append(dict(n=n, symbol=m['symbol'], split=m['split'], cluster=m['cluster'],
            auto_exact=old['exact'], given_context_exact=all(hits.values()),
            reference_grade_wrong=grade_wrong, clock_wrong=clock_wrong,
            references=[{k: c[k] for k in ('dim', 'at', 'side', 'input_sha', 'reference')} for c in cs]))
        if b['grades'] != a['grades'] or b['research_horizon'] != a['group']:
            changes.append(dict(n=n, symbol=m['symbol'], split=m['split'],
                old_exact=old['exact'], new_exact=new['exact'], old_grades=b['grades'], new_grades=a['grades'],
                old_group=b['research_horizon'], new_group=a['group'], reference_group=m['group']))
    assert (totals['all']['auto_exact'], totals['all']['auto_flat'], totals['all']['auto_group']) == (45, 310, 126)
    assert (totals['all']['given_context_exact'], totals['all']['given_context_flat']) == (63, 423)
    assert (totals['all']['lk_candidate_exact'], totals['all']['lk_candidate_flat'], totals['all']['lk_candidate_group']) == (46, 309, 124)
    notes = []
    for m in manifest:
        doc = read(source / f"{m['n']:03}_逐维精读.json")
        for d in DIMS:
            note = doc.get(d + '_note', '')
            spans = [[int(a), int(b)] for a, b in re.findall(r'K(\d+)\s*[–—−~至到-]\s*K?(\d+)(?![\d.])', note)]
            coords = [int(k) for k in re.findall(r'K(\d+)', note)]
            if spans or coords:
                notes.append(dict(n=m['n'], dimension=d, split=m['split'],
                    status='candidate_only_requires_semantic_review', note=note, ranges=spans,
                    points=coords, reference_cells=[c for c in indexed[m['n']] if c['dim']==d],
                    source=str(source / f"{m['n']:03}_逐维精读.json")))
    # Named coordinate ledgers are historical independent-judgment evidence, not teacher truth.
    ledgers = {}
    for name in ('SF先行段坐标监督.tsv', 'SF末次调整留出坐标.tsv', 'PT测试事件登记.tsv'):
        rows = [line.split('\t') for line in (trial / name).read_text().splitlines() if line.strip()]
        ledgers[name] = dict(rows=len(rows), cases=len({r[0] for r in rows}), source=str(trial/name),
                            status='historical_ledger_needs_cutoff_and_note_alignment')
    parent = read(trial / '开发父窗监督.json')
    coverage = dict(grade_denominators=refs, parent_ledger=dict(rows=len(parent),
                    cases=len({r['n'] for r in parent}), source=str(trial/'开发父窗监督.json')),
                    historical_coordinate_ledgers=ledgers,
                    note_candidates=dict(rows=len(notes), by_dimension=Counter(r['dimension'] for r in notes)),
                    warning='Text extraction is a review queue, not a coordinate ground truth or fact accuracy score.')
    priority = dict(reference_context_single_errors=Counter(r['reference_grade_wrong'][0] for r in errors
                    if len(r['reference_grade_wrong']) == 1),
                    auto_failed_with_reference_context_exact=[r['n'] for r in errors
                    if r['given_context_exact'] and not r['auto_exact']],
                    auto_failed_with_clock_error=sum(bool(r['clock_wrong']) and not r['auto_exact'] for r in errors),
                    intrinsic_module_scores='not yet available: saved final grades include upstream gating and corrections')
    save(out/'baseline.json', dict(totals=totals, dimensions=dimension, coverage=coverage, priority=priority,
         provenance_checks=checked,
         target=dict(exact=137, cases=182, flat_items=601, group_cases=182),
         unscored_dimension_slots=182*6-len(cells),
         caveat='Given-context grades are contextual final outputs, not independent raw module grades.'))
    save(out/'case_errors.json', errors)
    save(out/'lk_changes.json', changes)
    save(out/'coordinate_review_queue.json', notes)
    print(json.dumps(dict(totals=totals, dimensions=dimension, coverage=coverage, priority=priority), ensure_ascii=False, indent=2))


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    for arg in ('study', 'source', 'out'): p.add_argument(arg, type=Path)
    run(**vars(p.parse_args()))
