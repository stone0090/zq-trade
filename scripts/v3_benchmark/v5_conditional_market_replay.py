"""One closed market snapshot in, one structurally gated observation horizon out."""
import argparse
from collections import Counter,defaultdict
from pathlib import Path

import joblib

from evaluate_v3_frozen import read,save,LABELS
from v3_event_locator import proposals
from v5_boundary_replay import predict_market
from v5_conditional_watch import decision,inputs


def infer(snapshot,bundle,boundary,stages):
    old=predict_market(snapshot,bundle,boundary)
    f=inputs(snapshot['dataset'],old['bar'],old['direction'],stages['names'])
    assert old['entry_sha']==f['sha']
    result,weights=decision(f,old['grades'],old['horizon'],stages['heads'],'recover_only')
    if result!=old['horizon']:
        assert old['horizon']==LABELS['other'] and old['grades']['sf'] in ('1st','2nd')
        assert result!=LABELS['week'] or all(old['grades'][k] in ('S','A') for k in ('pt','lk'))
    return dict(**old,prior_horizon=old['horizon'],research_horizon=result,weights=weights,
                recovered=result!=old['horizon'])


def run(study,source,trial):
    folder=trial/'整理中断与承接/原始行情分档回放'
    ds=read(source/'读图行情.json');meta=read(study/'manifest.json')
    models={}
    for p in (trial/'前置修正组合回放').glob('*.joblib'):
        base=joblib.load(p);profile=p.stem
        guard=joblib.load(trial/f'DL九十根单路回放/{profile}.joblib')
        stages=joblib.load(folder/f'{profile}.joblib')
        assert set(base['train_clusters'])==set(stages['train_clusters'])
        models[profile]=(base,guard,stages)
    original=read(trial/'DL九十根单路回放/predictions.json')
    output=[]
    for m in meta:
        n=m['n'];a=original[str(n)];profile=a['profile'];base,guard,stages=models[profile]
        assert m['cluster'] not in base['train_clusters']
        market=ds[str(n)];snapshot=dict(dataset=market,sha256=m['sha']);keys,X=proposals(market);cache={}
        for arm in ('previous','all_dl','cells'):
            locator=base['locator'] if arm=='previous' else joblib.load(folder/f'locator_{arm}_{profile}.joblib')
            coord=keys[int(locator.predict_proba(X)[:,1].argmax())][:2]
            if coord not in cache:
                v=infer(snapshot,{**base,'locator':locator},guard,stages)
                assert (v['bar'],v['direction'])==coord
                cache[coord]=v
            output.append(dict(n=n,arm=arm,profile=profile,**cache[coord]))
    save(folder/'三种定位逐例实跑.json',output)
    cells=read(study/'full-visits-cells.json');by_id={r['n']:r for r in meta}
    hard={r['n'] for r in read(trial/'完整性与分层.json')['cases'] if r['hard']}
    refs={r['n']:r for r in read(trial/'整理中断与承接/保留关注对照.json')['rows'] if r['arm']=='recover_only'}
    stats=defaultdict(Counter)
    for r in output:
        n=r['n'];m=by_id[n];arm=r['arm'];result=r['research_horizon'];ref=m['group']
        if arm=='previous':
            assert (r['prior_horizon'],result)==(original[str(n)]['horizon'],refs[n]['pred'])
        scopes=['all',m['split']]+(['hard'] if n in hard else [])
        actual=[c for c in cells if c['n']==n]
        matched=[c for c in actual if (c['at'],c['side'])==(r['bar'],r['direction'])]
        correct=sum(r['grades'][c['dim']]==c['reference'] for c in matched)
        for scope in scopes:
            stats[arm+'/'+scope].update(cases=1,exact=int(result==ref),missed=int(result==LABELS['other']!=ref),
                                       false=int(ref==LABELS['other']!=result),cells=len(actual),located=len(matched),
                                       strict=correct,watch_right=int(result==ref!=LABELS['other']))
    save(folder/'三种定位全库统计.json',stats)
    print({k:dict(v) for k,v in stats.items()})


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for key in ('study','source','trial'):p.add_argument(key,type=Path)
    run(**vars(p.parse_args()))
