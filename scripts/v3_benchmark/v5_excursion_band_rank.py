"""Can confirmed parent swings locate the reference pressure before asking for a grade?"""
import argparse
from collections import Counter,defaultdict
from pathlib import Path

import numpy as np
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from evaluate_v3_frozen import fingerprint,read,save
from v5_parent_excursions import excursions
from v5_band_diagnostic import reaction_facts
from v5_band_close_transition import observed_layers


def options(bars, window, prior, bounds=None, wick=False):
    half=(prior[1]-prior[0])/2
    prior_mid=np.mean(prior)
    unit=max(float(np.median([b['High']-b['Low'] for b in bars[-64:]])),1.e-8)
    last=bars[-1]['Close']
    start, end = bounds if bounds is not None else (0, len(bars)-2)
    _,turns=excursions(bars[start:end+1],'long',wick=wick)
    for turn in turns:
        turn['bars']=[start+i for i in turn['bars']]
    candidates={}
    for c in [dict(level=prior_mid,bars=[],width=0,step=0,min_retreat=0),*turns]:
        raw=c['level'];level=float(raw)
        if level in candidates:
            continue
        band=[level-half,level+half]
        physical=list(map(float,reaction_facts(window,band)))
        conditions,_=observed_layers(window,band)
        visits=c['bars']
        x=[(level-prior_mid)/unit,(level-last)/unit,len(visits),
           np.log1p(visits[-1]-visits[0]) if visits else 0,
           np.log1p(len(bars)-1-visits[-1]) if visits else 0,
           c['step'],c['width']/180,np.log1p(c['min_retreat']),*physical]
        candidates[level]=dict(center=level,coords=visits,x=x,grade_features=physical+conditions)
    return list(candidates.values()),unit


def distance(level,band):
    return max(0,band[0]-level,level-band[1])


def run(study,source,trial):
    dest=trial/'父结构独立退离与前置否决'
    reference=read(trial/'整理中断与承接/主价带中心及宽度隔离回放.json')['rows']
    market=read(source/'读图行情.json')
    parents={r['n']:r for r in read(trial/'开发父窗监督.json')}
    calibration={r['cluster'] for r in read(study/'manifest.json') if r['n'] in (9,52)}
    pool=[]
    for r in reference:
        n=r['n'];parent=parents[n];ds=market[str(n)]
        at=parent['at'];assert parent['side']=='long'
        bars=ds['bars'][:at+1]
        assert fingerprint({**ds,'bars':bars,'cutoff':bars[-1]['time']})==parent['sha']
        w=read(trial/f'修正后配对/predictions/{n:03}.json')['scores'][f'{at}_long']['a']['window']
        window=bars[w['start']:min(at,w['end']+1)]
        q=r['arms'];candidates,unit=options(bars,window,q['market']['band'])
        np.testing.assert_allclose(candidates[0]['grade_features'],q['market']['x'],atol=1e-5)
        pool.append(dict(n=n,cluster=r['cluster'],profile=r['profile'],truth=q['given_both']['band'],
                         grade=r['target'],known_features=q['given_both']['x'],choices=candidates,unit=unit))
    rows=[];stats=defaultdict(Counter)
    for path in (study/'profiles-visits').glob('*.json'):
        groups=set(read(path)['train_clusters'])
        train=[r for r in pool if r['cluster'] in groups]
        test=[r for r in pool if r['profile']==path.stem]
        if not test: continue
        assert all(r['cluster'] not in groups for r in test)
        samples=[(r,v) for r in train for v in r['choices']]
        scorer=RandomForestRegressor(n_estimators=128,max_depth=3,min_samples_leaf=6,random_state=421,n_jobs=1)
        scorer.fit([v['x'] for _,v in samples],
                   [np.log1p(abs(v['center']-np.mean(r['truth']))/r['unit']) for r,v in samples],
                   sample_weight=[1/len(r['choices']) for r,_ in samples])
        graded=[r for r in train if r['grade'] in ('A','B')]
        grader=make_pipeline(StandardScaler(),LogisticRegression(C=.25,class_weight='balanced',max_iter=500))
        grader.fit([r['known_features'] for r in graded],[r['grade'] for r in graded])
        for r in test:
            opts=r['choices'];rank=scorer.predict([v['x'] for v in opts]);j=int(np.argmin(rank))
            best=min(range(len(opts)),key=lambda i:abs(opts[i]['center']-np.mean(r['truth'])))
            summary={}
            for name,i in [('old',0),('ranked',j),('oracle',best)]:
                c=opts[i];dist=distance(c['center'],r['truth'])/r['unit']
                center_error=abs(c['center']-np.mean(r['truth']))/r['unit']
                grade=str(grader.predict([c['grade_features']])[0])
                summary[name]=dict(index=i,grade=grade,dist=dist,center_error=center_error)
                for scope in ['all']+(['outside'] if r['cluster'] not in calibration else []):
                    stats[name+'/'+scope].update(n=1,inside=int(dist==0),error=center_error,pt=int(grade==r['grade']))
            rows.append(dict(n=r['n'],profile=r['profile'],target=r['truth'],grade=r['grade'],centers=[c['center'] for c in opts],
                             coordinates=[c['coords'] for c in opts],results=summary))
    assert len(rows)==65 and stats['old/all']['pt']==40
    save(dest/'65例主价带候选与分级.json',dict(scores=stats,rows=rows))
    print({k:(v['inside'],round(v['error']/v['n'],2),v['pt'],v['n']) for k,v in stats.items()})


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for n in ('study','source','trial'):p.add_argument(n,type=Path)
    run(**vars(p.parse_args()))
