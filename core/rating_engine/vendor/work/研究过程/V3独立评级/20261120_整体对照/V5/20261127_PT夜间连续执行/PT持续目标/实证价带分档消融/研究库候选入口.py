"""Preserve the accepted baseline input used by the next PT-only experiment."""
from collections import Counter
from pathlib import Path
import runpy

HERE = Path(__file__).resolve().parent
BASE = HERE.parent / '研究库完整增量-repeat-price.json'
trial = runpy.run_path(str(HERE / '同价跨窗实际门禁.py'))
scope, guard, previous = (trial[k] for k in ('scope', 'guard', 'model'))


def rows(role):
    assert role in ('development', 'validation')
    evidence_file = HERE / (role + '重复报价整链.json')
    accepted = scope.read(BASE)
    assert accepted['checkpoint_improved'] and scope.sha(evidence_file) == accepted['proof_files'][role]
    changes = scope.read(evidence_file)['changed']
    for row, p, reading in previous['rows'](role):
        i = row['id']
        q = changes.get(i, p)
        assert guard['point'](p) == guard['point'](q)
        assert all(p['grades'][k] == q['grades'][k] for k in ('dl', 'lk'))
        yield row, q, None if i in changes else reading


def run():
    checkpoint = scope.read(BASE)
    records = {}
    overall = Counter()
    for role in ('development', 'validation'):
        inputs, truth, by_type = {}, {}, Counter()
        for row, p, reading in rows(role):
            ident = row['id']
            inputs[ident], truth[ident] = p, row['reference']
            grade = guard['record'](row['reference'], p)
            if grade['prefix'].get('pt') is not False:
                continue
            cell = next(c for c in row['reference']['cells'] if c['dim'] == 'pt')
            exact = (cell['at'], cell['side'], cell['input_sha']) == guard['point'](p)
            kind = 'upstream_or_wrong_input' if not exact or grade['prefix']['dl'] is False else (
                p['grades']['pt'] + '→' + cell['reference'])
            by_type[kind] += 1
        assert guard['score'](inputs, truth) == checkpoint['role_scores'][role]['candidate']
        overall.update(by_type)
        records[role] = dict(sorted(by_type.items()))
    assert sum(overall.values()) + checkpoint['role_scores']['research_230']['candidate']['prefix']['pt']['correct'] == 159
    records['research_230'] = dict(sorted(overall.items()))
    scope.save_once(HERE / '固定入口余项.json',
                    dict(base=scope.sha(BASE), scope=scope.sha(scope.ACTIVE),
                         source=scope.sha(Path(__file__)), counts=records))
    print(records)


if __name__ == '__main__':
    run()

