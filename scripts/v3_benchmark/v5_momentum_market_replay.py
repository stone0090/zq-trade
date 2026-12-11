"""Single-snapshot V5 research inference with the fold's physical momentum head."""
import argparse
from collections import Counter
from pathlib import Path

import joblib
from evaluate_v3_frozen import LABELS, read, save
from v5_conditional_market_replay import infer
from v5_momentum_bodies import decide, price_facts


def infer_market(snapshot,base,boundary,stages,momentum):
    old=infer(snapshot,base,boundary,stages)
    bars=snapshot['dataset']['bars'][:old['bar']+1]
    facts=price_facts(bars,old['direction'])
    grade=decide(old['grades']['dn'],facts,momentum,'joint')
    return dict(**{k:v for k,v in old.items() if k!='grades'},
                grades={**old['grades'],'dn':grade},prior_dn=old['grades']['dn'],momentum=facts)


def run(study,source,trial):
    dest=trial/'动能实体与回吐'
    stages_dir=trial/'整理中断与承接/原始行情分档回放'
    heads={}
    for p in (trial/'前置修正组合回放').glob('*.joblib'):
        profile=p.stem
        heads[profile]=(joblib.load(p),joblib.load(trial/f'DL九十根单路回放/{profile}.joblib'),
                        joblib.load(stages_dir/f'{profile}.joblib'),joblib.load(dest/f'{profile}.joblib')['joint'])
    market=read(source/'读图行情.json')
    meta=read(study/'manifest.json')
    profiles={r['n']:r['profile'] for r in read(stages_dir/'三种定位逐例实跑.json') if r['arm']=='previous'}
    predictions={}
    for r in meta:
        n=r['n']
        models=heads[profiles[n]]
        assert r['cluster'] not in models[0]['train_clusters']
        predictions[n]=infer_market(dict(dataset=market[str(n)],sha256=r['sha']),*models)
    save(dest/'纯行情单路结果.json',predictions)
    # Reference and development predictions enter only after the market-only receipts exist.
    earlier={r['n']:r for r in read(stages_dir/'三种定位逐例实跑.json') if r['arm']=='previous'}
    expected=read(dest/'同输入逐项回放.json')
    automatic={r['n']:r for r in expected['rows'] if r['auto']}
    assert len(predictions)==len(automatic)==182
    summary=Counter()
    for r in meta:
        n=r['n'];out=predictions[n];old=earlier[n];pred=out['research_horizon']
        assert out['entry_sha']==old['entry_sha'] and pred==old['research_horizon']
        assert out['prior_dn']==old['grades']['dn']
        assert out['grades']=={**old['grades'],'dn':automatic[n]['result']['joint']}
        summary.update(cases=1,exact=int(pred==r['group']),false=int(pred!=LABELS['other']==r['group']),
                       missed=int(pred==LABELS['other']!=r['group']))
    for c in read(study/'full-visits-cells.json'):
        out=predictions[c['n']]
        matched=(out['bar'],out['direction'])==(c['at'],c['side'])
        summary.update(cells=1,strict=int(matched and out['grades'][c['dim']]==c['reference']))
    assert summary['strict']==expected['full']['joint/all']['strict']
    summary['given']=expected['full']['joint/all']['hit']
    save(dest/'单路计分.json',summary)
    print(summary)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    for n in ('study','source','trial'):parser.add_argument(n,type=Path)
    run(**vars(parser.parse_args()))
