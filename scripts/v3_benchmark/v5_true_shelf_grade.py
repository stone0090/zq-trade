"""Learn TY quality on the specifically adjudicated interval; infer its endpoints separately."""
import argparse
from collections import Counter, defaultdict
from pathlib import Path

import joblib
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from evaluate_v3_frozen import read,save,fingerprint
from v3_entry_events import gated
from v5_joint_replay import case_features
from v5_momentum_bodies import price_facts,decide
from v5_terminal_localizer import load_charts,model,window_rows


def infer(options,locator,grade):
    # Use only the candidates ending before the market-derived beginning of the push.
    eligible=[v for v in options if v[3][2]>0]
    x=np.array([v[3] for v in eligible])
    ranks=locator.decision_function(x)
    best=np.argsort(-ranks,kind='stable')[:3]
    weights=np.exp(ranks[best]-max(ranks[best]))
    forecast=grade.predict_proba(x[best])
    return dict(first=str(grade.classes_[forecast[0].argmax()]),
                average=str(grade.classes_[np.average(forecast,axis=0,weights=weights).argmax()]),
                candidates=[list(eligible[i][:2]) for i in best])


def run(study,source,trial):
    dest=trial/'按实段学习末端质量'
    market=read(source/'读图行情.json')
    annotated=load_charts(study,source,trial)
    manifest=read(study/'manifest.json')
    cells=read(study/'full-visits-cells.json')
    ty={r['n']:r for r in cells if r['dim']=='ty'}
    labels={}
    for r in annotated:
        ref=r['reference']
        correct=next(o for o in r['options'] if o[:2]==ref)
        labels[r['n']]=dict(features=correct[3],ref=ty[r['n']]['reference'],span=ref)
    original=read(trial/'整理中断与承接/全库级联回放.json')['rows']
    old={r['n']:r['grades'] for r in original if r['arm']=='control'}
    last=read(trial/'动能实体与回吐/同输入逐项回放.json')['rows']
    prior_dn={(r['n'],r['key']):r for r in last}
    stats=defaultdict(Counter)
    shown=defaultdict(Counter)
    results=[]
    for path in (trial/'前置修正组合回放').glob('*.joblib'):
        p=path.stem
        bundle=joblib.load(path)
        dn_head=joblib.load(trial/f'动能实体与回吐/{p}.joblib')['joint']
        tr=set(bundle['train_clusters'])
        held_id={r['identity'] for r in annotated if r['profile']==p}
        training={r['identity']:r for r in annotated if r['cluster'] in tr and
                  r['split']=='development' and r['identity'] not in held_id}
        locator=model(training.values())
        grade=make_pipeline(StandardScaler(),LogisticRegression(C=.10,max_iter=750))
        grade.fit([labels[r['n']]['features'] for r in training.values()],
                  [labels[r['n']]['ref'] for r in training.values()])
        joblib.dump(dict(locator=locator,quality=grade),dest/f'{p}.joblib')
        for m in manifest:
            n=m['n']
            if not any(r['profile']==p for (idx,_),r in prior_dn.items() if idx==n):
                continue
            assert m['cluster'] not in tr
            obs=market[str(n)]
            assert fingerprint(obs)==m['sha']
            for key,prev in old[n].items():
                at,side=key.split('_');at=int(at)
                bars=obs['bars'][:at+1]
                clock=prior_dn[n,key]
                base={**prev,'dn':clock['result']['joint']}
                if prev['sf'] not in ('1st','2nd'):
                    results.append(dict(n=n,key=key,auto=clock['auto'],grades={k:base for k in ('previous','first','average')}))
                    continue
                options=window_rows(bars,side)
                proposal=infer(options,locator,grade)
                dn=base['dn']
                if dn=='不适用' and any(proposal[k] in ('A','B','S') for k in ('first','average')):
                    f=case_features(obs,at,side,bundle['features'])
                    assert f['sha']==fingerprint({**obs,'bars':bars,'cutoff':bars[-1]['time']})
                    dn=str(bundle['grades']['dn'].predict([f['vector']])[0])
                    if dn in ('S','A') and f['vector'][bundle['features'].index('body_advance')]<=0:
                        dn='待定'
                    dn=decide(dn,price_facts(bars,side),dn_head,'joint')
                preds={'previous':base}
                for arm in ('first','average'):
                    preds[arm]=gated({**base,'ty':proposal[arm],'dn':dn})
                results.append(dict(n=n,key=key,auto=clock['auto'],proposal=proposal,grades=preds))
            if n in labels:
                v=ty[n];k=f"{v['at']}_{v['side']}"
                chart=next(z for z in annotated if z['n']==n)
                inferred=infer(chart['options'],locator,grade)
                oracle=str(grade.predict([labels[n]['features']])[0])
                values={'previous':old[n][k]['ty'],'oracle':oracle,**{a:inferred[a] for a in ('first','average')}}
                for arm,val in values.items():
                    shown[arm+'/'+m['split']].update(n=1,hit=int(val==v['reference']))
    forms={(r['n'],r['key']):r for r in results}
    by_id={r['n']:r for r in manifest}
    for c in cells:
        r=forms[c['n'],f"{c['at']}_{c['side']}"]
        for arm,g in r['grades'].items():
            hit=g[c['dim']]==c['reference']
            for scope in ('all',by_id[c['n']]['split'],c['dim']):
                stats[arm+'/'+scope].update(n=1,hit=int(hit),strict=int(hit and r['auto']))
    assert stats['previous/all']=={'n':601,'hit':419,'strict':308}
    save(dest/'全库级联回放.json',dict(stats=stats,explicit=shown,rows=results))
    print({k:dict(v) for k,v in stats.items() if k.endswith(('/all','/ty','/dn','/validation'))})
    print(dict(shown))


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for n in ('study','source','trial'):p.add_argument(n,type=Path)
    run(**vars(p.parse_args()))
