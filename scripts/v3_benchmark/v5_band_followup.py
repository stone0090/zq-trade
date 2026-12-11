"""Hold the observation model and its scale fixed while changing the retested price."""
import argparse
from collections import Counter,defaultdict
from pathlib import Path

import joblib
import numpy as np

from evaluate_v3_frozen import LABELS,read,save
from v5_observation_path import evidence
from v5_attention_confidence import choices


def run(study,source,d):
    refs={v['n']:v for v in read(d/'价带错因诊断/output.json')['rows']}
    clocks={v['n']:v for v in read(study/'full-visits-cells.json') if v['dim']=='pt'}
    manifest=read(study/'manifest.json');market=read(source/'读图行情.json')
    models={p.stem:joblib.load(p) for p in (d/'组合版全库回放').glob('*.joblib')}
    rows=[];stats=defaultdict(Counter)
    for r in manifest:
        n=r['n'];j=read(d/f'组合版全库回放/predictions/{n:03}.json');bundle=models[j['profile']]
        bands=read(d/f'价带排序回放/predictions/{n:03}.json')['rows']
        assert r['cluster'] not in bundle['train_clusters'] and j['source']==r['sha']
        contexts=[('automatic',j['at'],j['side'],j['grades'])]
        if n in refs:
            c=clocks[n];assert refs[n]['prefix_sha']==c['input_sha']
            contexts.append(('given',c['at'],c['side'],j['given'][f"{c['at']}_{c['side']}"]))
        for context,at,side,g in contexts:
            price=bands[f'{at}_{side}']['rank']['band']
            variants={'fixed':None,'auto_band':np.mean(price) if price and side=='long' else None}
            if context=='given':variants['reference_band']=np.mean(refs[n]['explicit_price'])
            for arm,center in variants.items():
                pred,confidence=choices(bundle['attention'],evidence(market[str(n)]['bars'],at,side,center))
                gate=g['dl']=='S' and g['pt'] in ('A','B','S') and g['lk'] in ('A','B','S') and g['sf'] in ('1st','2nd')
                out=pred if gate and confidence>=j['threshold'] else j['v3']
                if context=='automatic' and arm=='fixed':assert out==j['conservative']
                for mode,value in (('conservative',out),('guarded',pred if gate else j['v3'])):
                    counter=stats[context+'_'+arm+'_'+mode]
                    counter.update(dict(n=1,exact=int(value==r['group']),
                        false_watch=int(value!=LABELS['other']==r['group']),missed_watch=int(value==LABELS['other']!=r['group']),
                        two=int(value==r['group']==LABELS['fortnight'])))
                rows.append(dict(n=n,context=context,arm=arm,center=center,at=at,side=side,confidence=confidence,
                                 gate=gate,hypothesis=pred,output=out,reference=r['group']))
    save(d/'关注价带单因素回放.json',dict(stats=stats,rows=rows))
    print(dict(stats))


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ('study','source','d'):p.add_argument(k,type=Path)
    a=p.parse_args();run(a.study,a.source,a.d)
