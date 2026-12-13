"""Verify that the official fixed-entry path reproduces the sealed predictions."""
from core.rating_engine.paths import REPO_ROOT
import argparse
from collections import defaultdict
from contextlib import ExitStack
from unittest.mock import patch
import hashlib
import json
import os
from pathlib import Path
import sys
import time

HERE = Path(__file__).resolve().parent
MODULES = HERE.parent
STUDY = MODULES.parent.parent
BLIND = MODULES / '新来源盲测_DL98'
DEPLOY = BLIND / '173修复_有效启动'
WORKER = DEPLOY / '正式版50例DL46_确认短台优先'
SEALED = DEPLOY / '正式173部署/冷算-f15544c06dfe'
REPO = REPO_ROOT

sys.path[:0] = [str(p) for p in (REPO, BLIND, WORKER, DEPLOY,
                                  DEPLOY / '公共入口_收线验证')]
os.environ['LOKY_MAX_CPU_COUNT'] = '1'

from threadpoolctl import threadpool_limits
from market_runtime import MarketRuntime
from 未完成外沿试探的研究入口 import at
from 研究范围 import MARKET, Context, digest
from 固定行情入口的六维输出 import joint
import pt_membership_runtime as membership


def load(path):
    return json.loads(path.read_bytes())


def checksum(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def with_reference_letters(bank, ds, menu, pred, edits):
    point = (pred['bar'], pred['direction'])
    base_gate = joint.gated
    outer = membership.outer_clock.predict
    trace = []

    def gate(grades):
        out = base_gate({**grades, **edits})
        trace.append(dict(stage='gate', input=grades, output=out))
        return out

    def guard_review(snapshot, bundle):
        review = membership.pt_return_retest.review

        def retain(data, at_index, side, grades, *args, **kwargs):
            assert (at_index, side) == point
            assert digest(Context.freeze(data, at_index, side).dataset) == pred['entry_sha']
            updated, details = review(data, at_index, side, grades, *args, **kwargs)
            if updated['pt'] != edits['pt']:
                assert grades['pt'] == edits['pt'], (grades, updated)
                trace.append(dict(stage='retain', grades=grades, discarded=updated, details=details))
                return grades.copy(), dict(old=edits['pt'], new=edits['pt'], study_retain_reference=True)
            return updated, details

        with patch.object(membership.pt_return_retest, 'review', retain):
            return outer(snapshot, bundle)

    with ExitStack() as stack:
        stack.enter_context(patch.object(joint, 'gated', gate))
        if 'pt' in edits:
            stack.enter_context(patch.object(membership.outer_clock, 'predict', guard_review))
        out = at(bank, ds, menu, point, pred['grades']['dl'])
    assert trace
    assert all(out[k] == pred[k] for k in ('bar', 'direction', 'entry_sha'))
    assert out['grades']['dl'] == pred['grades']['dl']
    return dict(edits=edits, result=out, trace=trace,
                effective=all(out['grades'][d] == letter for d, letter in edits.items()))


def main(limit, part, interventions, worker, workers):
    started = time.monotonic()
    manifest_path = WORKER / '发布封存.json'
    release = checksum(manifest_path)
    manifest = load(manifest_path)
    for p, wanted in manifest['files'].items():
        assert checksum(Path(p)) == wanted, p
    index = load(SEALED / 'all-核验.json')
    assert index['release'] == release
    members = load(MODULES / '180例_DL逐层优化/正式180例清单.json')
    markets = load(MARKET)
    refs = defaultdict(dict)
    for row in load(STUDY / 'full-visits-cells.json'):
        refs[row['n']][row['dim']] = row

    rows = []
    for member in members:
        n = member['n']
        path = SEALED / f'{n:03}.json'
        assert checksum(path) == index['files'][str(n)]
        saved = load(path)['response']
        assert saved['release'] == release and saved['input_sha'] == member['sha']
        pred = saved['prediction']
        coord = (pred['bar'], pred['direction'], pred['entry_sha'])
        cells = refs[n]
        wrong = {dim: cell['reference'] for dim, cell in cells.items()
                 if (cell['at'], cell['side'], cell['input_sha'], cell['reference']) != (*coord, pred['grades'][dim])}
        dl_ok = 'dl' not in wrong and pred['grades']['dl'] == 'S'
        fix = {dim: truth for dim, truth in wrong.items() if dim in ('pt', 'lk')
               and (cells[dim]['at'], cells[dim]['side'], cells[dim]['input_sha']) == coord}
        if member['split'] == 'development' and dl_ok:
            rows.append((member, pred, wrong, fix))
    rows.sort(key=lambda x: (not x[3], x[0]['n']))
    selected = rows[:limit] if part == 'pilot' else [row for row in rows if row[3]]
    selected = selected[worker::workers]
    assert selected
    cachefile = HERE / '真实门禁四臂-pilot-0of1.json'
    completed = {}
    if part == 'all' and interventions and cachefile.is_file():
        cached = load(cachefile)
        assert cached['release'] == release
        completed = {row['n']: row for row in cached['rows'] if not row['diff']}
    measurements = []
    bank = None
    with threadpool_limits(limits=1):
        for member, pred, wrong, fix in selected:
            n = member['n']
            if n in completed:
                row = completed[n]
                assert row['base'] == pred and row['fix'] == fix and row['wrong'] == wrong
                measurements.append(row)
                print(n, 'reuse exact pilot intervention', flush=True)
                continue
            ds = markets[str(n)]
            point = (pred['bar'], pred['direction'])
            assert digest(ds) == member['sha']
            assert digest(Context.freeze(ds, *point).dataset) == pred['entry_sha']
            if bank is None:
                bank = MarketRuntime(manifest['banks']).engine
            menu = bank.engine.menu(ds)
            actual = at(bank, ds, menu, point, pred['grades']['dl'])
            diff = {k:[pred[k],actual[k]] for k in pred if pred[k] != actual[k]}
            observations = bank.engine.observations(ds,*point)
            arms = {}
            if interventions and not diff:
                for arm, dims in (('pt',{'pt'}), ('lk',{'lk'}), ('both',{'pt','lk'})):
                    edits = {d: truth for d, truth in fix.items() if d in dims}
                    cached = next((data for data in arms.values() if data['edits'] == edits), None)
                    if cached is not None:
                        arms[arm] = cached
                    elif not edits:
                        arms[arm] = dict(edits=edits, result=actual, trace=[], effective=True)
                    else:
                        arms[arm] = with_reference_letters(bank, ds, menu, pred, edits)
                    outcome = arms[arm]['result']
                    arms[arm]['wrong'] = [dim for dim, c in refs[n].items()
                                          if (c['at'],c['side'],c['input_sha'],c['reference']) !=
                                          (*point,outcome['entry_sha'], outcome['grades'][dim])]
            row = dict(n=n, symbol=ds['symbol'], cluster=member.get('cluster'), entry_sha=pred['entry_sha'],
                       point=point, wrong=wrong, fix=fix, base=pred, observed=actual, diff=diff,
                       spans=observations[1], bands=observations[3].facts,
                       groups_same=actual['group']==pred['group'], arms=arms)
            measurements.append(row)
            print(n, sorted(wrong), 'matches' if not diff else diff,
                  {name:(row['effective'],row['wrong']) for name,row in arms.items()},
                  'seconds', round(time.monotonic()-started,2), flush=True)
    name = f'{"真实门禁四臂" if interventions else "无改动对照"}-{part}-{worker}of{workers}.json'
    (HERE / name).write_text(json.dumps(dict(release=release, rows=measurements), ensure_ascii=False, indent=2, allow_nan=False))
    print('exact match:', sum(not row['diff'] for row in measurements), '/', len(measurements), flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--limit', type=int, default=6)
    parser.add_argument('--part', choices=('pilot','all'), default='pilot')
    parser.add_argument('--interventions',action='store_true')
    parser.add_argument('--worker',type=int,default=0)
    parser.add_argument('--workers',type=int,default=1)
    args = parser.parse_args()
    main(args.limit, args.part, args.interventions, args.worker, args.workers)
