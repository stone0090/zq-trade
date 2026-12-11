"""Separate actual body progress, gaps and close-to-extreme giveback for DN."""
import argparse
from collections import Counter, defaultdict
from pathlib import Path

import joblib
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from evaluate_v3_frozen import fingerprint, read, save
from v3_entry_events import measure_entry


def price_facts(bars,side):
    n=int(measure_entry(bars,side)['proposal_bars'])
    assert 1<=n<=3
    pre=bars[:-n]
    sign=1 if side=='long' else -1
    o,c,h,l=(sign*np.array([r[k] for r in bars[-n:]]) for k in
             ('Open','Close','High' if sign==1 else 'Low','Low' if sign==1 else 'High'))
    reference=max(float(np.median([r['High']-r['Low'] for r in pre[-32:]])),1e-8)
    local=max(float(np.median([abs(r['Close']-r['Open']) for r in pre[-8:]])),reference*.1)
    bodies=c-o
    gaps=o-np.r_[sign*pre[-1]['Close'],c[:-1]]
    assert np.isclose(sum(bodies)+sum(gaps),c[-1]-sign*pre[-1]['Close'])
    tip=h[-1]-max(o[-1],c[-1])
    wick=tip/max(abs(bodies[-1]),local*.1)
    return dict(single=[float(wick)],joint=[float(wick),float(sum(bodies)/local),
                float(max(h)-c[-1])/max(float(sum(abs(bodies))),local*.1),
                float(sum(np.maximum(gaps,0)))/reference,float(sum(np.minimum(bodies,0)))/reference,n],
                bodies=bodies.tolist(),gaps=gaps.tolist(),tip=float(tip),start=len(pre))


def decide(prior, facts, head, field):
    if prior!='S':
        return prior
    return str(head.predict([facts[field]])[0])


def run(study,source,trial):
    folder=trial/'动能实体与回吐'
    data=read(source/'读图行情.json')
    cases=read(study/'manifest.json')
    cells=read(study/'full-visits-cells.json')
    source_base=trial/'整理中断与承接'
    controls={r['n']:r['grades'] for r in read(source_base/'全库级联回放.json')['rows'] if r['arm']=='control'}
    actual={r['n']:r for r in read(source_base/'原始行情分档回放/三种定位逐例实跑.json') if r['arm']=='previous'}
    labels={(c['n'],f"{c['at']}_{c['side']}"):c for c in cells if c['dim']=='dn'}
    data_by_key={}
    for m in cases:
        n=m['n'];ds=data[str(n)]
        assert fingerprint(ds)==m['sha']==actual[n]['source_sha']
        auto=f"{actual[n]['bar']}_{actual[n]['direction']}"
        for k,g in {**controls[n],auto:actual[n]['grades']}.items():
            if k in controls[n] and k==auto:
                assert controls[n][k]==actual[n]['grades']
            at,side=k.split('_')
            bars=ds['bars'][:int(at)+1]
            label=labels.get((n,k))
            if label:
                assert fingerprint({**ds,'bars':bars,'cutoff':bars[-1]['time']})==label['input_sha']
            data_by_key[n,k]=dict(n=n,key=k,symbol=m['symbol'],cluster=m['cluster'],split=m['split'],
                                 auto=k==auto,profile=actual[n]['profile'],identity=(m['symbol'],bars[-1]['time'],side),
                                 base=g['dn'],ref=label['reference'] if label else None,facts=price_facts(bars,side))
    rows=[];stats=defaultdict(Counter)
    for f in (study/'profiles-visits').glob('*.json'):
        groups=set(read(f)['train_clusters'])
        test=[r for r in data_by_key.values() if r['profile']==f.stem]
        seen={r['identity'] for r in test}
        train={r['identity']:r for r in data_by_key.values() if r['split']=='development'
               and r['cluster'] in groups and r['identity'] not in seen and r['ref'] in ('S','A')}
        y=[r['ref'] for r in train.values()]
        heads={}
        for arm in ('single','joint'):
            head=make_pipeline(StandardScaler(),LogisticRegression(C=1,max_iter=600))
            heads[arm]=head.fit([r['facts'][arm] for r in train.values()],y)
        joblib.dump(heads,folder/f'{f.stem}.joblib')
        for r in test:
            assert r['cluster'] not in groups
            result={'previous':r['base']}
            for arm,head in heads.items():
                result[arm]=decide(r['base'],r['facts'],head,arm)
            rows.append(dict(**r,result=result))
            if r['ref']:
                for arm,pred in result.items():
                    for scope in ['all',r['split'],r['ref']]:
                        stats[arm+'/'+scope].update(n=1,hit=int(pred==r['ref']),
                             strict=int(r['auto'] and pred==r['ref']),fixed=int(pred==r['ref']!=r['base']),
                             lost=int(r['base']==r['ref']!=pred))
    lookup={(r['n'],r['key']):r for r in rows}
    scores=defaultdict(Counter)
    for c in cells:
        n=c['n'];k=f"{c['at']}_{c['side']}"
        record=lookup[n,k]
        for arm in ('previous','single','joint'):
            value=record['result'][arm] if c['dim']=='dn' else controls[n][k][c['dim']]
            for scope in ('all',record['split']):
                scores[arm+'/'+scope].update(n=1,hit=int(value==c['reference']),
                                             strict=int(record['auto'] and value==c['reference']))
    assert len(labels)==stats['previous/all']['n']==30 and stats['previous/all']['hit']==13
    assert scores['previous/all']=={'n':601,'hit':414,'strict':304}
    save(folder/'同输入逐项回放.json',dict(dn=stats,full=scores,rows=rows))
    print(dict(scores))


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for n in ('study','source','trial'):p.add_argument(n,type=Path)
    run(**vars(p.parse_args()))
