"""Attempt end-of-series watch recovery only after price evidence at two compatible estimates."""
import argparse
from collections import Counter,defaultdict
from pathlib import Path
import joblib
import numpy as np
from evaluate_v3_frozen import LABELS,fingerprint,read,save
from v3_entry_events import measure_entry
from v5_band_recovery_quality import independent_returns
from v5_bound_excursion_replay import prepare


def state(ds,index,model):
    bars=ds['bars'];start=bars[:index+1];key=f'{index}_long'
    bundle=prepare(ds,key,wick=True)
    if not bundle:return dict(status='no_parent')
    opts,unit=bundle
    chosen=opts[int(np.argmin(model.predict([v['x'] for v in opts])))]
    a,b=sorted([opts[0]['center'],chosen['center']])
    out=dict(centers=[a,b],turns=chosen['coords'])
    if b-a>unit:return dict(**out,status='separate_edges')
    if not chosen['coords']:return dict(**out,status='no_second_estimate')
    lo,hi=a-.25*unit,b+.25*unit
    first=len(start)-int(measure_entry(start,'long')['proposal_bars'])
    # Recoveries must refer to the same identified parent used by the selector.
    from evaluate_v3_frozen import analyze
    prefix={**ds,'bars':start,'cutoff':start[-1]['time']}
    span=analyze(dict(dataset=prefix,sha256=fingerprint(prefix)),'long')['structure']['main']
    origin,end=span
    hist=bars[origin:min(end+1,first)]
    visits=independent_returns(hist,[lo,hi],unit)
    out.update(band=[lo,hi],prior_visits=[[origin+i for i in v] for v in visits])
    if len(visits)<2:return dict(**out,status='tests_missing')
    body=[i for i in range(first,index+1) if bars[i]['Close']>hi and bars[i]['Open']<=hi
          and min(bars[i]['Open'], bars[i-1]['Close'])<=lo]
    if not body:return dict(**out,status='not_crossed')
    cross=body[-1];out.update(cross=cross)
    last=len(bars)-1;z=bars[last]
    if cross==last and z['High']-z['Close']<=z['Close']-z['Open']:
        return dict(**out,status='fresh',near=z['Close']-hi<=unit)
    left=False;touch=None;reaction=None
    for i in range(cross+1,last+1):
        bar=bars[i]
        if bar['Close']<lo:
            return dict(**out,status='lost_level',lost=i)
        if not left:
            left=bar['Low']>hi
        elif bar['Low']<=hi and bar['High']>=lo:
            touch=i;reaction=None
        elif touch is not None and i>touch and bar['Close']>hi and bar['Close']>bars[touch]['High']:
            reaction=i
    if reaction is not None and z['Close']>=hi:
        return dict(**out,status='returned',touch=touch,reaction=reaction,near=z['Close']-hi<=unit)
    return dict(**out,status='waiting',touch=touch)


def run(study,source,trial):
    dest=trial/'父结构独立退离与前置否决';current=read(dest/'单路全库行情推理.json')
    markets=read(source/'读图行情.json');meta=read(study/'manifest.json')
    profiles=read(study/'learned-events.json')
    heads={p.name.split('-折外')[0]:joblib.load(p) for p in dest.glob('*-折外选价及分级.joblib')}
    rows=[];stats=defaultdict(Counter)
    for r in meta:
        n=r['n'];old=current[str(n)];g=old['grades'];ds=markets[str(n)]
        assert fingerprint(ds)==r['sha']==old['source_sha']
        head=heads[profiles[str(n)]['profile']];assert r['cluster'] not in head['train_sources']
        base=old['research_horizon'];live=g['dl']=='S' and g['sf'] in ('1st','2nd') and all(g[d] in ('S','A','B') for d in ('pt','lk'))
        diagnostic=state(ds,old['bar'],head['selector']) if old['direction']=='long' and live and base==LABELS['other'] else dict(status='outside')
        for arm,admit in [('fresh',{'fresh'}),('return',{'returned'}),('both',{'fresh','returned'})]:
            pred=base
            if diagnostic['status'] in admit:
                pred=LABELS['week'] if diagnostic['near'] and 'B' not in (g['pt'],g['lk']) else LABELS['fortnight']
            rows.append(dict(n=n,arm=arm,old=base,pred=pred,actual=r['group'],entry=old['bar'],diagnostic=diagnostic))
            for scope in ('all',r['split']):
                z=stats[arm+'/'+scope];y=r['group'];z.update(n=1,correct=int(pred==y),gain=int(base!=y==pred),loss=int(base==y!=pred),
                      false=int(y==LABELS['other']!=pred),miss=int(pred==LABELS['other']!=y))
    save(dest/'双价位真实回踩与末根分档.json',dict(stats=stats,rows=rows))
    print({k:z for k,z in stats.items() if k.endswith('/all')})
    print([(r['n'],r['diagnostic']['status'],r['actual'],r['pred']) for r in rows if r['arm']=='both' and r['old']!=r['pred']])


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ('study','source','trial'):p.add_argument(k,type=Path)
    run(**vars(p.parse_args()))
