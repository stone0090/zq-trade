"""Audit remaining locked PT paths using the previously recorded runtime receipts."""
from collections import Counter
from pathlib import Path
import runpy

HERE = Path(__file__).resolve().parent
TARGET = HERE.parent
PREVIOUS = TARGET / '缺口外沿独立试价/研究库候选入口.py'
state = runpy.run_path(str(PREVIOUS))
scope, guard = (state[k] for k in ('scope', 'guard'))
BASE = TARGET / '研究库完整增量-outside-unsettled.json'
CEILING = TARGET / '真实门禁上限/上限实测.json'


def rows(role):
    path = HERE / (role + '高位未收整链.json')
    checkpoint = scope.read(BASE)
    assert checkpoint['checkpoint_improved'] and scope.sha(path) == checkpoint['proof_files'][role]
    changes = scope.read(path)['changed']
    for row, p, reading in state['rows'](role):
        i = row['id']
        q = changes.get(i, p)
        assert guard['point'](q) == guard['point'](p) == guard['point'](row['published'])
        assert all(q['grades'][k] == p['grades'][k] == row['published']['grades'][k] for k in ('dl', 'lk'))
        yield row, q, None if i in changes else reading


def run():
    old = scope.read(CEILING)
    assert old['gt_used_for_technical_ceiling_only'] and old['stamp']['scope'] == scope.sha(scope.ACTIVE)
    aggregate, packs, sources = Counter(), {}, {}
    for role in ('development', 'validation'):
        truth, automatic, counts = {}, {}, Counter()
        matrix = Counter()
        for row, p, _ in rows(role):
            i, data = row['id'], row['dataset']
            truth[i], automatic[i] = row['reference'], p
            scored = guard['record'](row['reference'], p)['prefix']
            if 'pt' not in scored:
                continue
            counts['total'] += 1
            if scored['pt']:
                counts['already_correct'] += 1
                continue
            cell = next(c for c in row['reference']['cells'] if c['dim'] == 'pt')
            if not scored['dl'] or (cell['at'], cell['side'], cell['input_sha']) != guard['point'](p):
                counts['preceding_or_fixed_context_miss'] += 1
                continue
            pair = p['grades']['pt'] + '→' + cell['reference']
            counts['aligned_PT_miss'] += 1
            matrix[pair] += 1
            record = old['cases'].get(i)
            if not record or record['role'] != role or record['change'] != pair:
                counts['no_current_locked_receipt'] += 1
                continue
            path = CEILING.parent / '逐例回执' / (i + '.json')
            receipt = scope.read(path)
            assert receipt['stamp'] in (old['stamp'], old['prior_completed_receipt'])
            assert receipt['market_sha'] == scope.scope.digest(data) and receipt['target'] == cell['reference']
            assert receipt['checks'] == record['checks']
            sources[i] = scope.sha(path)
            if receipt['control'] != p:
                counts['no_current_locked_receipt'] += 1
                continue
            q = receipt['unrestricted_result']
            enough = (all(receipt['checks'].values()) and guard['point'](p) == guard['point'](q)
                      and q['grades']['pt'] == cell['reference']
                      and all(p['grades'][k] == q['grades'][k] for k in ('dl', 'lk')))
            counts['locked_route_demonstrated' if enough else 'locked_route_failed'] += 1

        assert guard['score'](automatic, truth) == scope.read(BASE)['role_scores'][role]['candidate']
        assert counts['already_correct'] + counts['aligned_PT_miss'] + counts['preceding_or_fixed_context_miss'] == counts['total']
        packs[role] = dict(counts=counts, remaining_grade_pairs=dict(matrix),
                          arithmetic_upper=counts['already_correct'] + counts['aligned_PT_miss'],
                          demonstrated_upper=counts['already_correct'] + counts['locked_route_demonstrated'])
        aggregate.update(counts)
    packs['research_230'] = dict(counts=aggregate,
                                 arithmetic_upper=aggregate['already_correct'] + aggregate['aligned_PT_miss'],
                                 demonstrated_upper=aggregate['already_correct'] + aggregate['locked_route_demonstrated'])
    scope.save_once(HERE / '锁定入口余项门禁核算.json', dict(base=scope.sha(BASE), scope=scope.sha(scope.ACTIVE),
                    source=scope.sha(Path(__file__)), old_ceiling=scope.sha(CEILING),
                    diagnostic_only=True, proof_files=sources, results=packs))
    for role, x in packs.items():
        print(role, x, flush=True)


if __name__ == '__main__':
    run()

