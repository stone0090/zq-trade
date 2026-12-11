"""Replay newly proposed PT levels inside the same parent on all bound frozen entries."""
import argparse
from collections import Counter,defaultdict
from pathlib import Path

import joblib
import numpy as np
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from evaluate_v3_frozen import LABELS,analyze,fingerprint,read,save
from v3_entry_events import RATED
from v5_band_diagnostic import auto_band
from v5_excursion_band_rank import options, distance


def prepare(dataset, key, parent=None, wick=False):
    at,side=key.split('_')
    if side!='long':
        return []
    at=int(at);bars=dataset['bars'][:at+1]
    if parent is None:
        prefix={**dataset,'bars':bars,'cutoff':bars[-1]['time']}
        main=analyze(dict(dataset=prefix,sha256=fingerprint(prefix)),side)['structure']['main']
    else:
        main=parent
    if not main:
        return []
    start,end=main
    end=min(end,at-1)
    if end-start<5:
        return []
    window=bars[start:end+1]
    choices,unit=options(bars,window,auto_band(window),(start,end),wick=wick)
    assert all(all(start<=i<=end for i in v['coords']) for v in choices)
    return choices,unit


def train(records, groups):
    allowed=[r for r in records if r['cluster'] in groups]
    rg=RandomForestRegressor(n_estimators=128,max_depth=3,min_samples_leaf=6,random_state=421,n_jobs=1)
    examples=[(r,v) for r in allowed for v in r['opts']]
    rg.fit([v['x'] for r,v in examples],[np.log1p(abs(v['center']-np.mean(r['truth']))/r['unit']) for r,v in examples],
           sample_weight=[1/len(r['opts']) for r,v in examples])
    ag=[r for r in allowed if r['target'] in ('A','B')]
    classifier=make_pipeline(StandardScaler(),LogisticRegression(C=.25,class_weight='balanced',max_iter=500))
    classifier.fit([r['known'] for r in ag],[r['target'] for r in ag])
    return rg,classifier


def predict(pair, model):
    if not pair:
        return {}
    opts,_=pair;rg,grade=model
    best=opts[int(np.argmin(rg.predict([v['x'] for v in opts])))]
    return dict(original=opts[0]['center'],level=best['center'],coords=best['coords'],
                grade=str(grade.predict([best['grade_features']])[0]))


def run(study,source,trial,wick=False):
    dest=trial/'父结构独立退离与前置否决'
    if wick:
        dest=dest/'实测影线极值'
        dest.mkdir(exist_ok=True)
    ref=read(trial/'整理中断与承接/主价带中心及宽度隔离回放.json')['rows']
    parents={r['n']:r for r in read(trial/'开发父窗监督.json')}
    markets=read(source/'读图行情.json')
    manifest=read(study/'manifest.json')
    by_id={m['n']:m for m in manifest}
    old={r['n']:r for r in read(trial/'释放可评与止步/前置断层同窗回放.json')['rows']}
    auto=read(trial/'释放可评与止步/断层单路行情结果.json')
    cells=read(study/'full-visits-cells.json')
    stops=read(trial/'按实段学习末端质量/前置否决的同窗审计.json')['rows']
    profiles=read(study/'learned-events.json')
    cache={};examples=[]
    for m in manifest:
        n=m['n'];ds=markets[str(n)]
        assert fingerprint(ds)==m['sha']
        for k,v in old[n]['values'].items():
            if v['paired']['pt'] in ('A','B'):
                cache[n,k]=prepare(ds,k,wick=wick)
    for r in ref:
        n=r['n'];par=parents[n];key=f"{par['at']}_long"
        assert by_id[n]['split']=='development'
        w=read(trial/f'修正后配对/predictions/{n:03}.json')['scores'][key]['a']['window']
        result=prepare(markets[str(n)],key,(w['start'],w['end']),wick=wick)
        if (n,key) in cache:
            assert result==cache[n,key]
        opts,unit=result
        examples.append(dict(n=n,key=key,cluster=r['cluster'],opts=opts,unit=unit,truth=r['arms']['given_both']['band'],
                             target=r['target'],known=r['arms']['given_both']['x']))
    stats=defaultdict(Counter);prices=defaultdict(Counter);results=[]
    for path in (study/'profiles-visits').glob('*.json'):
        groups=set(read(path)['train_clusters'])
        model=train(examples,groups)
        joblib.dump(model,dest/f'{path.stem}-同窗价带.joblib')
        for m in manifest:
            n=m['n']
            if profiles[str(n)]['profile']!=path.stem:continue
            assert m['cluster'] not in groups
            rect=old[n];ak=rect['auto']
            observed={k:predict(cache.get((n,k)),model) for k in rect['values']}
            for record in examples:
                if record['n']!=n:continue
                obs=predict((record['opts'],record['unit']),model)
                v=prices['all'];v.update(n=1,old=int(distance(obs['original'],record['truth'])==0),
                                new=int(distance(obs['level'],record['truth'])==0),pt=int(obs['grade']==record['target']))
            for arm in ('previous','changed_band','three_reactions'):
                response={}
                for k,v in rect['values'].items():
                    g=v['paired'].copy();x=observed[k]
                    if arm!='previous' and x and x['coords'] and (arm!='three_reactions' or len(x['coords'])>=3):
                        g['pt']=x['grade']
                    response[k]=g
                pred=auto[str(n)]['research_horizon']
                if pred==LABELS['week'] and response[ak]['pt']=='B' and rect['values'][ak]['paired']['pt']!='B':
                    pred=LABELS['fortnight']
                results.append(dict(n=n,profile=path.stem,arm=arm,auto=ak,pred=pred,grades=response,level=observed))
                for scope in ('all',m['split']):
                    z=stats[arm+'/'+scope]
                    z.update(n=1,horizon=int(pred==m['group']),false=int(pred!=LABELS['other']==m['group']),
                             missed=int(pred==LABELS['other']!=m['group']))
                    for c in cells:
                        if c['n']!=n:continue
                        k=f"{c['at']}_{c['side']}";hit=response[k][c['dim']]==c['reference']
                        z.update(cells=1,hit=int(hit),strict=int(hit and k==ak))
                    for v in stops:
                        if v['n']==n:
                            z.update(slots=len(v['blocked']),over=sum(response[v['key']][d] in RATED for d in v['blocked']))
    previous=stats['previous/all']
    assert [previous[k] for k in ('n','horizon','cells','hit','strict','slots','over')]==[182,126,601,419,308,406,145]
    save(dest/'同窗价带整库回放.json',dict(prices=prices,stats=stats,rows=results))
    print(prices,[(k,v['horizon'],v['hit'],v['strict'],v['over']) for k,v in stats.items()])


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for n in ('study','source','trial'):p.add_argument(n,type=Path)
    p.add_argument('--wick',action='store_true')
    run(**vars(p.parse_args()))
