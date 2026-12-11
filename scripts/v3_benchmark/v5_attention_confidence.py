"""Choose when to trust a follow-up watch using only inner training sources."""
import argparse
from collections import Counter
from pathlib import Path

import numpy as np
from sklearn.model_selection import GroupKFold

from evaluate_v3_frozen import LABELS, read, save
from v5_observation_path import evidence, scorer

NONE, WEEK, TWO = (LABELS[k] for k in ('other','week','fortnight'))
# Absolute posterior for the proposed class; the last option retains the baseline.
THRESHOLDS = (.45, .60, .75, 1.01)


def train(rows):
    attention = scorer([(r['given'], r['truth'] != NONE) for r in rows])
    pace = scorer([(r['given'],r['truth'] == TWO) for r in rows if r['truth'] in (WEEK,TWO)])
    return attention, pace


def choices(models, x):
    att, pace = (float(m.predict_proba([x])[0][list(m.classes_).index(True)]) for m in models)
    if att < .5:
        return NONE, 1-att
    return (TWO if pace > .5 else WEEK), att*max(pace,1-pace)


def run(study,source,trial):
    manifest = read(study/'manifest.json')
    ds = read(source/'读图行情.json')
    clock = {c['n']:c for c in read(study/'full-visits-cells.json') if c['dim']=='dl'}
    old = {r['n']:r for r in read(trial/'入口至末根回放/report.json')['predictions']}
    rows=[]
    for r in manifest:
        n=r['n']
        base=read(trial/f'修正后配对/predictions/{n:03}.json')
        at,side=base['origins']['old'][:2]
        target=clock[n]
        bars=ds[str(n)]['bars']
        g=base['scores'][f'{at}_{side}']['control']['grades']
        permitted=g['dl']=='S' and g['pt'] in ('A','B','S') and g['lk'] in ('A','B','S') and g['sf'] in ('1st','2nd')
        rows.append(dict(n=n,profile=old[n]['profile'],cluster=r['cluster'],split=r['split'],truth=r['group'],
                         given=evidence(bars,target['at'],target['side']),auto=evidence(bars,at,side),permitted=permitted,
                         baseline=read(study/f'baseline/{n:03}.json')['horizon']))
    outcomes=[]; gates={}
    for profile in sorted({r['profile'] for r in rows}):
        clusters=set(read(study/'profiles-visits'/f'{profile}.json')['train_clusters'])
        tr=[r for r in rows if r['split']=='development' and r['cluster'] in clusters]
        inner=[]
        for ti,vi in GroupKFold(4).split(tr,groups=[r['cluster'] for r in tr]):
            group=[tr[i] for i in ti]
            if len({r['truth'] for r in group if r['truth'] in (WEEK,TWO)})<2:
                continue
            models=train(group)
            for i in vi:
                r=tr[i];proposal,confidence=choices(models,r['given'])
                inner.append((r,proposal,confidence))
        # Every source carries one vote. Evaluate the changed decision over the baseline.
        # Use manual event inputs only on inner training; entry heads at inference use the OOF locator.
        def utility(t):
            scores={}
            for r,proposal,confidence in inner:
                v=int((proposal if confidence>=t else r['baseline'])==r['truth'])-int(r['baseline']==r['truth'])
                scores.setdefault(r['cluster'],[]).append(v)
            return float(np.mean([np.mean(s) for s in scores.values()]))
        threshold=max(THRESHOLDS,key=lambda t:(utility(t),t))
        gates[profile]=dict(threshold=threshold,inner_n=len(inner),utility={str(t):utility(t) for t in THRESHOLDS})
        models=train(tr)
        for r in rows:
            if r['profile']!=profile:continue
            assert r['cluster'] not in clusters
            pred,conf=choices(models,r['auto'])
            prior=old[r['n']]['outputs']['guarded']
            assert (pred if r['permitted'] else r['baseline']) == prior
            result=pred if r['permitted'] and conf>=threshold else r['baseline']
            outcomes.append(dict(n=r['n'],profile=profile,split=r['split'],truth=r['truth'],prior=prior,pred=result,
                                 confidence=conf,v3=r['baseline']))
    stats={}
    for split in ('all','development','validation'):
        cohort=[r for r in outcomes if split=='all' or r['split']==split]
        stats[split]={a:sum(r[a]==r['truth'] for r in cohort) for a in ('v3','prior','pred')}
        stats[split]['false_watch']=sum(r['pred']!=NONE==r['truth'] for r in cohort)
        stats[split]['missed_watch']=sum(r['pred']==NONE!=r['truth'] for r in cohort)
    assert len(outcomes)==182
    save(trial/'末端可信度验证.json',dict(gates=gates,stats=stats,rows=outcomes))
    print(stats,{k:v['threshold'] for k,v in gates.items()})


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for key in ('study','source','trial'):p.add_argument(key,type=Path)
    a=p.parse_args();run(a.study,a.source,a.trial)
