"""Verify the conservative SF evidence branch through the market-only V5 path."""
import argparse
from collections import Counter
from pathlib import Path

import joblib
from evaluate_v3_frozen import LABELS,analyze,classify,read,save
from v5_adverse_gap_evidence import unresolved_gap
from v5_momentum_market_replay import infer_market
from v5_release_stop_replay import observations


def predict(snapshot,original,stop_models):
    old=infer_market(snapshot,*original)
    g=old['grades']
    if g['sf'] not in ('1st','2nd') or 'B' not in (g['pt'],g['lk']):
        return dict(**old,release_stopped=False)
    side=old['direction'];bars=snapshot['dataset']['bars'][:old['bar']+1]
    witness=unresolved_gap(bars,side)
    if not witness:
        return dict(**old,release_stopped=False)
    x=observations(bars,side)
    probs={k:float(head.predict_proba([x[k]])[0,1]) for k,head in stop_models.items()}
    if min(probs.values())>=.5:
        return dict(**old,release_stopped=False,witness=witness,eligibility=probs)
    horizon=old['research_horizon']
    if old['recovered'] or old['horizon_source']=='located_event_to_close':
        final=analyze(snapshot,'auto')
        horizon=LABELS[classify(final['grades'],final.get('components'))[0]]
    return {**old,'grades':{**g,**dict.fromkeys(('sf','ty','dn'),'不适用')},
            'research_horizon':horizon,'release_stopped':True,'witness':witness,'eligibility':probs}


def run(study,source,trial):
    directory=trial/'释放可评与止步'
    datasets=read(source/'读图行情.json');meta=read(study/'manifest.json')
    cache=trial/'整理中断与承接/原始行情分档回放'
    assignments={r['n']:r['profile'] for r in read(cache/'三种定位逐例实跑.json') if r['arm']=='previous'}
    models={}
    for f in (trial/'前置修正组合回放').glob('*.joblib'):
        p=f.stem
        original=[joblib.load(f),joblib.load(trial/f'DL九十根单路回放/{p}.joblib'),
                  joblib.load(cache/f'{p}.joblib'),joblib.load(trial/f'动能实体与回吐/{p}.joblib')['joint']]
        stop={k:joblib.load(directory/f'{p}-{k}.joblib') for k in ('facts','with_contour')}
        models[p]=(original,stop)
    predictions={}
    for r in meta:
        n=r['n'];models_n=models[assignments[n]]
        assert r['cluster'] not in models_n[0][0]['train_clusters']
        predictions[n]=predict(dict(dataset=datasets[str(n)],sha256=r['sha']),*models_n)
    save(directory/'断层单路行情结果.json',predictions)
    oracle=read(directory/'前置断层同窗回放.json')
    expected={r['n']:r for r in oracle['rows']}
    stats=Counter()
    for r in meta:
        n=r['n'];v=predictions[n];trial_row=expected[n];key=f"{v['bar']}_{v['direction']}"
        assert key==trial_row['auto'] and v['grades']==trial_row['values'][key]['paired']
        pred=v['research_horizon']
        stats.update(charts=1,horizon=int(pred==r['group']),false=int(r['group']==LABELS['other']!=pred),
                     missed=int(pred==LABELS['other']!=r['group']),stopped=int(v['release_stopped']))
    for c in read(study/'full-visits-cells.json'):
        v=predictions[c['n']]
        stats.update(cells=1,strict=int(v['grades'][c['dim']]==c['reference'] and
                     (v['bar'],v['direction'])==(c['at'],c['side'])))
    summary=oracle['stats']['paired/all']
    assert all(stats[k]==summary[k] for k in ('charts','horizon','false','missed','cells','strict'))
    save(directory/'断层单路计分.json',{**summary,'automatic_stops':stats['stopped']})
    print(summary,stats['stopped'])


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ('study','source','trial'):p.add_argument(k,type=Path)
    run(**vars(p.parse_args()))
