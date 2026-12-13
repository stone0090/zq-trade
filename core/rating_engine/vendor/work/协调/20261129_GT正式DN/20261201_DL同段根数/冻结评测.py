from core.rating_engine.paths import VENDOR_WORK_ROOT
from collections import Counter
from contextlib import closing
from pathlib import Path
import json
import os
import runpy
import sqlite3
import sys

ROOT = Path(__file__).resolve().parent
PROD = ROOT.parent
V5 = (VENDOR_WORK_ROOT / '研究过程/V3独立评级/20261120_整体对照/V5')
BASIS = V5/'20261127_PT夜间连续执行/LK正式基线独立验证/去重冻结229/冻结与验收.py'
ADDED = PROD/'20261130_DL反例补样/入库回执.json'
DIMS = ('dl','pt','lk','sf','ty','dn')
ROLES = {'development':'训练集','validation':'验证集'}


def read(path):
    return json.loads(path.read_bytes())


def points(prediction):
    return prediction['bar'], prediction['direction'], prediction['entry_sha']


def expected(cell):
    return cell['at'], cell['side'], cell['input_sha'], cell['reference']


def metrics(rows, outputs):
    out = Counter()
    hits = {}
    for row in rows:
        result = outputs[row['id']]
        pred = result['prediction']
        cells = {c['dim']:c for c in row['reference']['cells']}
        assert len(cells) and 'dl' in cells
        actual = {}
        reachable = True
        admitted = True
        for dim in DIMS:
            if dim not in cells:
                admitted = False
                continue
            obs = result[dim+'_observation'] if dim in ('sf','ty') else pred
            grade = obs[dim] if dim in ('sf','ty') else pred['grades'][dim]
            current = (*points(obs),grade) == expected(cells[dim])
            actual[dim] = current
            out[dim+'_n'] += 1
            out[dim+'_hit'] += current
            if admitted:
                out[dim+'_prefix_n'] += 1
                reachable = reachable and current
                out[dim+'_prefix_hit'] += reachable
            if dim == 'dl':
                at, side, sha, label = expected(cells[dim])
                out['direction'] += pred['direction'] == side
                out['clock'] += (pred['bar'],pred['entry_sha']) == (at,sha)
                out['entry'] += points(pred) == (at,side,sha)
                out['grade'] += grade == label
        valid_group = row['reference'].get('group')
        if valid_group:
            out['opportunity_n'] += 1
            out['opportunity_hit'] += valid_group == pred['group']
        out['n'] += 1
        out['whole'] += all(actual.values())
        out['flat'] += sum(actual.values())
        out['flat_n'] += len(actual)
        hits[row['id']] = actual
    return dict(out),hits


def freeze():
    raise RuntimeError("此研究入口未随评级运行时迁入")


def main():
    ops,release,rows,diffs = freeze()
    assert Counter(r['role'] for r in rows)=={'development':188,'validation':55}
    summary = {}
    details = {}
    for scope in ('development','validation','old','all'):
        chosen = [r for r in rows if scope=='all' or r['role']==scope or r['sample']==scope]
        summary[scope], hits = metrics(chosen,{r['id']:r['live'] for r in chosen})
        details[scope] = hits
    print(json.dumps({'summary':summary,'page_vs_frozen':diffs},ensure_ascii=False),flush=True)
    ops['scope'].save_once(ROOT/'基线汇总.json',dict(release=release,metrics=summary,
                                  page_vs_frozen=diffs,hits=details))
    for role in ROLES:
        ops['scope'].save_once(ROOT/(role+'-冻结输入.json'),
                              [r for r in rows if r['role']==role])


if __name__ == '__main__':
    main()
