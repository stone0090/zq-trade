"""Measure proposal coverage with a later SF cutoff, keeping entry and model fixed."""
import json
from pathlib import Path
import runpy
import subprocess
import sys
from unittest.mock import patch

import numpy as np

HERE = Path(__file__).resolve().parent
OUTPUT = HERE / '仅改SF观察截点-训练组.json'


def read_rank(runs, observed, score):
    left = observed[0]
    return sorted(((int(a), int(b), float(score(x))) for a,b,x in runs if a >= left),
                  key=lambda item: -item[2])


def measure(runtime, item):
    from v5_prior_release import measure_entry
    head = runtime.model.engine.sf
    market, p, ctx = (item[k] for k in ('market', 'prediction', 'context'))
    at, side = p['bar'], p['direction']

    def score(features):
        norm = (np.asarray(features) - head['mean']) / head['scale']
        return runtime.assembly.expit(norm @ head['beta'][:-1] + head['beta'][-1])

    def last_only(bars, direction):
        return {**measure_entry(bars, direction), 'proposal_bars': 1.}

    original = runtime.assembly.sf_features(market, at, side)
    with patch('v5_prior_release.measure_entry', last_only):
        recut = runtime.assembly.sf_features(market, at, side)
    assert original['launch'] == ctx['launch'] and recut['launch'] == at
    assert original['sha'] == recut['sha'] == p['entry_sha']
    before = read_rank(original['runs'], ctx['observed'], score)
    after = read_rank(recut['runs'], ctx['observed'], score)
    old_ends = {(a,b) for a,b,_ in before}
    new = [item for item in after if item[1] >= ctx['launch']-2 and item[:2] not in old_ends]
    return dict(symbol=market['symbol'], side=side, bar=at, original_launch=ctx['launch'],
                original_best=before[0] if before else None, recut_best=after[0] if after else None,
                newly_visible=new)


def worker():
    runtime = runpy.run_path(str(HERE / '完整父窗运行入口.py'))['Worker']().previous
    with runtime.deps.threadpool_limits(limits=1):
        for line in sys.stdin:
            print(json.dumps(measure(runtime, json.loads(line)),allow_nan=False),flush=True)


def main():
    control = runpy.run_path(str(HERE / '完整父窗阶段验收.py'))
    lab, setup, state, scope, phase, lock = control['context']()
    closed = scope.read(HERE / '完整父窗逐例验收.json')
    assert closed['lock'] == lock
    rows, old = control['grades'](state, 'development', phase)
    studio = setup['LK'].parent.parent
    selected, inputs = {}, []
    counts = dict(eligible=0, short_window=0, new_actions=0, new_above_cutoff=0, correct_first_crossed=0)
    for row in rows:
        key = row['id']
        p = closed['cold'].get(key, {}).get('prediction', old[key])
        got = state['guard']['record'](row['reference'],p)
        grade = setup['accepted_sf'](state,row,p,got)
        if not grade or p['grades']['sf'] != '1st':
            continue
        counts['eligible'] += 1
        ctx = lab['archive'](row,state,studio,p)
        if not ctx['observed'] or ctx['launch'] >= p['bar']:
            continue
        counts['short_window'] += 1
        selected[key] = grade
        inputs.append(dict(market=row['dataset'], prediction=p, context=ctx))
    data = ''.join(json.dumps(item,allow_nan=False)+'\n' for item in inputs)
    proc = subprocess.run([sys.executable,'-I','-B',str(__file__),'worker'],input=data,text=True,
                          capture_output=True,timeout=120,check=True)
    outcomes = {}
    for (key,grade), item in zip(selected.items(),map(json.loads,proc.stdout.splitlines()),strict=True):
        new = item['newly_visible']
        if new:
            counts['new_actions'] += 1
            if new[0][2] > .5:
                counts['new_above_cutoff'] += 1
                counts['correct_first_crossed'] += grade=='1st'
        outcomes[key] = {**item, 'grade':grade}
    scope.save_once(OUTPUT,dict(source=scope.sha(HERE/'完整父窗逐例验收.json'),counts=counts,rows=outcomes))
    print(counts,flush=True)
    for item in outcomes.values():
        print(item['symbol'],item['grade'],item['original_best'],item['recut_best'],
              item['newly_visible'][:1],flush=True)


if __name__ == '__main__':
    worker() if len(sys.argv)>1 else main()
