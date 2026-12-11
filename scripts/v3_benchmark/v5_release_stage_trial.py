"""Nested source-disjoint test of whether absence of a prior run supports a first release."""
import argparse
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

from evaluate_v3_frozen import read, save, fingerprint
from v3_entry_events import gated
from v5_prior_release import fit, prior_runs
from v5_release_adjustment import adjustment, load_spans


def features(data, at, side):
    bars=data['bars'][:at+1]
    launch,runs=prior_runs(bars,side)
    sign=1 if side=='long' else -1
    price={k:sign*np.asarray([row[k] for row in bars]) for k in ('High','Low','Close','Open')}
    enriched=[(a,b,x+adjustment(price,launch,side,a,b)) for a,b,x in runs]
    sha=fingerprint({**data,'bars':bars,'cutoff':bars[-1]['time']})
    return dict(launch=launch,runs=enriched,sha=sha)


def score(head, record):
    if not record['runs']:
        return 0.,None
    values=head.predict_proba([v[2] for v in record['runs']])[:,1]
    best=int(values.argmax())
    return float(values[best]),record['runs'][best][:2]


def threshold(points):
    # Each point came from a ranker that did not train on this chart's source.
    best=0
    cutoff=None
    for limit in sorted({v[0] for v in points}):
        picked=[p for p in points if p[0]<=limit]
        first=[p for p in picked if p[1]=='1st']
        net=len(first)-sum(p[1]=='2nd' for p in picked)
        if net>best and len({p[2] for p in first})>=2:
            cutoff,best=limit,net
    return cutoff,best


def run(study,source,trial):
    meta={r['n']:r for r in read(study/'manifest.json')}
    cells=read(study/'full-visits-cells.json')
    markets=read(source/'读图行情.json')
    sf={c['n']:c for c in cells if c['dim']=='sf'}
    spans=load_spans(trial/'SF先行段坐标监督.tsv')
    spans[103]=(560,564)
    del spans[146]
    panels={};entries={};learn=[]
    for n,m in meta.items():
        j=read(trial/f'前置修正组合回放/predictions/{n:03}.json')
        panels[n]=j
        ds=markets[str(n)]
        assert fingerprint(ds)==j['source']==m['sha']
        auto=f"{j['at']}_{j['side']}"
        for key,g in {**j['given'],auto:j['grades']}.items():
            if g['sf']=='2nd':
                bar,side=key.split('_')
                entries[n,key]=features(ds,int(bar),side)
        if n in sf:
            c=sf[n];key=f"{c['at']}_{c['side']}"
            if (n,key) not in entries:
                entries[n,key]=features(ds,c['at'],c['side'])
            r=entries[n,key]
            assert r['sha']==c['input_sha']
            if m['split']=='development' and (n in spans or c['reference']=='1st'):
                tgt=spans.get(n)
                learn.append(dict(n=n,cluster=m['cluster'],target=tgt,runs=r['runs'],
                                  correct=[bool(tgt and abs(a-tgt[0])<=3 and abs(b-tgt[1])<=3) for a,b,_ in r['runs']]))
    result={};folds={};counts=defaultdict(Counter)
    for profile in sorted({v['profile'] for v in panels.values()}):
        train=set(read(study/'profiles-visits'/f'{profile}.json')['train_clusters'])
        eligible=[r for r in learn if r['cluster'] in train]
        subgroups=sorted({meta[n]['cluster'] for n,c in sf.items() if meta[n]['cluster'] in train})
        oof=[]
        for i in range(4):
            excluded=set(subgroups[i::4])
            if not excluded:continue
            rank=fit([r for r in eligible if r['cluster'] not in excluded])
            for n,c in sf.items():
                m=meta[n]
                if m['split']!='development' or m['cluster'] not in excluded:continue
                key=f"{c['at']}_{c['side']}"
                if c['reference'] not in ('1st','2nd'):continue
                value,_=score(rank,entries[n,key])
                oof.append((value,c['reference'],m['cluster']))
        cutoff,net=threshold(oof)
        rank=fit(eligible)
        folds[profile]=dict(threshold=cutoff,inner_net=net,inner_count=len(oof))
        for n,j in panels.items():
            if j['profile']!=profile:continue
            m=meta[n];assert m['cluster'] not in train
            auto=f"{j['at']}_{j['side']}"; changed={}
            for key,g in {**j['given'],auto:j['grades']}.items():
                if g['sf']!='2nd':continue
                value,span=score(rank,entries[n,key])
                if cutoff is not None and value<=cutoff:
                    altered=gated({**g,'sf':'1st'})
                    assert all(altered[d]==g[d] for d in g if d!='sf')
                    changed[key]=dict(span=span,score=value,sha=entries[n,key]['sha'])
            result[n]=dict(profile=profile,changed=changed)
            for c in (c for c in cells if c['n']==n):
                key=f"{c['at']}_{c['side']}"
                prev=j['given'][key][c['dim']]
                pred='1st' if key in changed and c['dim']=='sf' else prev
                hit=pred==c['reference']
                for group in ('all',m['split'],c['dim']):
                    counts[group].update(cells=1,given=int(hit),strict=int(hit and key==auto),
                                         corrected=int(hit and prev!=pred),regressed=int(not hit and prev==c['reference']))
    assert len(result)==182 and counts['all']['cells']==601
    save(trial/'SF首次二次全库回放.json',dict(folds=folds,counts=counts,cases=result))
    print(folds,counts['all'],counts['sf'])


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for key in ('study','source','trial'):p.add_argument(key,type=Path)
    run(**vars(p.parse_args()))
