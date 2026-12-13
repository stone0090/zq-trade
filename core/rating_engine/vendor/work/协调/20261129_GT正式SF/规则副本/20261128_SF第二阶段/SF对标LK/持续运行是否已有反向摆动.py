"""Check a continuous release using the already frozen two-unit turned-swing consumer."""
import ast
from collections import Counter
from pathlib import Path
import runpy

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SOURCE = ROOT.parent / '模块化研究/新来源盲测_DL98/已完成摆动归属.py'
READOUT = ROOT.parent / '20261128_SF先行释放/训练组基线与释放取证.json'
TRAIN = ROOT / 'SF同入口续验/58条训练组SF同入口.json'


def turn_path():
    # Reuse the pure measurement while avoiding that script's unrelated fitting imports.
    module = ast.parse(SOURCE.read_text())
    module.body = [node for node in module.body if isinstance(node, ast.FunctionDef) and node.name=='path']
    assert len(module.body)==1
    definitions = {'np':np}
    exec(compile(module,str(SOURCE),'exec'),definitions)
    return definitions['path']


def evidence(bars, side, view, ranked, path):
    obs = view['observed']
    if not obs:
        return None
    left,last = obs
    last = min(last,view['launch']-1)
    options = [r for r in ranked if left < r[0] <= r[1] <= last and r[2]>.5]
    if not options:
        return None
    a,b,prob = max(options,key=lambda r:r[2])
    outcomes = []
    for examined in (last-2,last-1,last):
        if examined<b:
            return None
        prices, turns = path(bars,side,examined,2.)
        pullbacks = [list(t[:3]) for t in turns if a<=t[0] and t[2]==1]
        last_open = [list(t[:3]) for t in turns if a<=t[0] and t[2]==-1]
        extends_prior = prices[examined] > max(prices[left:a])
        qualifies = bool(not pullbacks and extends_prior and prices[examined]-prices[a]>=2.)
        outcomes.append(dict(at=examined, observed_pullback=pullbacks, lows=last_open,
                         excursion=float(prices[examined]-prices[a]), new_endpoint=bool(extends_prior),
                         qualifies=qualifies))
    return dict(run=[a,b], probability=prob, partitions=outcomes,
                continuous=outcomes[-1]['qualifies'],
                stable=all(row['qualifies'] for row in outcomes))


def main():
    lab,setup,state,scope,_,_=runpy.run_path(str(ROOT/'完整父窗阶段验收.py'))['context']()
    dev=scope.read(TRAIN)['rows']
    prior=scope.read(READOUT)['rows']
    path=turn_path()
    studio=setup['LK'].parent.parent
    out, counts={}, Counter()
    for q in state['read_rows']():
        k=q['id']
        if k not in dev:
            continue
        assert q['role']=='development'
        ref=dev[k]
        p=ref['conditional']
        sf=ref['reference']
        if p['grades']['sf']!='2nd':
            continue
        counts.update(eligible=1)
        read=ref.get('evidence')
        if read:
            view,ranks=(read[x] for x in ('observation','ranked'))
        elif k in prior:
            facts=prior[k]
            assert facts['sf_read']['sha']==p['entry_sha']
            view,ranks=lab['archive'](q,state,studio,p),facts['ranked']
        else:
            continue
        proof=evidence(q['dataset']['bars'],p['direction'],view,ranks,path)
        if proof is None:
            continue
        expected=sf['reference']
        counts.update(n=1, continuous=proof['continuous'], stable=proof['stable'],
                      stable_gain=proof['stable'] and expected=='3rd',
                      stable_loss=proof['stable'] and expected=='2nd')
        out[k]=dict(symbol=ref['symbol'],grade=expected,read=proof)
    scope.save_once(HERE/'持续无反向摆动-训练验证.json',
                    dict(counts=counts,params=dict(turn_units=2.,history=scope.sha(SOURCE),
                         train=scope.sha(TRAIN),ranks=scope.sha(READOUT),rule=scope.sha(Path(__file__))),rows=out))
    print(dict(counts))
    for row in out.values():
        if row['grade']=='3rd' or row['read']['stable']:
            print(row['symbol'],row['grade'],row['read'])


if __name__=='__main__':
    main()
