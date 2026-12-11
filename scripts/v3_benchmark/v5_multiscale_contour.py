"""Isolated ordinal-structure trial using fixed, multiscale contrasts within a causal parent."""
import argparse
from collections import Counter,defaultdict
from itertools import combinations
from pathlib import Path

import joblib
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler
from sklearn.pipeline import make_pipeline

from evaluate_v3_frozen import LABELS, fingerprint, read, save
from v3_entry_events import DIMS, ORDER, STAGES, gated
from v5_joint_replay import case_features
from v5_terminal_span import measure

KERNELS=np.full((84,9),-1.)
for idx,positions in enumerate(combinations(range(9),3)):
    KERNELS[idx,list(positions)]=2.


def contour(rows,side):
    if len(rows)<16:return None
    sign=1 if side=='long' else -1
    high,low,close=(np.asarray([r[k] for r in rows]) for k in ('High','Low','Close'))
    channels=[sign*(high+low+2*close)/4,high-low]
    out=[]
    time=np.linspace(0,len(rows)-1,96)
    for series in channels:
        path=np.interp(time,np.arange(len(rows)),series)
        span=max(float(np.quantile(path,.9)-np.quantile(path,.1)),float(np.median(high-low)),1e-8)
        path=(path-np.median(path))/span
        for dilation in (1,2,4,8):
            windows=np.lib.stride_tricks.sliding_window_view(path,8*dilation+1)[:,::dilation]
            responses=windows@KERNELS.T
            half=len(responses)//2
            out.extend(np.mean(responses[:half]>.25,axis=0))
            out.extend(np.mean(responses[half:]>.25,axis=0))
    return np.asarray(out,dtype=np.float32)


def probs(head,row):
    return dict(zip(head.classes_,head.predict_proba([row])[0]))


def run(study,source,trial):
    manifest=read(study/'manifest.json')
    cells=read(study/'full-visits-cells.json')
    ds=read(source/'读图行情.json')
    saved=trial/'前置修正组合回放'
    bundles={p.stem:joblib.load(p) for p in saved.glob('*.joblib')}
    hard={r['n'] for r in read(trial/'完整性与分层.json')['cases'] if r['hard']}
    inputs={};joints={}
    for m in manifest:
        n=m['n'];market=ds[str(n)];j=read(saved/f'predictions/{n:03}.json');joints[n]=j
        bundle=bundles[j['profile']];keys=bundle['features']
        assert fingerprint(market)==j['source']==m['sha']
        cache=read(study/f'V5/features/{n:03}.json')['entries']
        proposals=read(trial/f'修正后配对/predictions/{n:03}.json')['scores']
        parent_keys=set(j['given'])|{f"{j['at']}_{j['side']}"}
        for key in sorted(parent_keys):
            at,side=key.split('_');at=int(at)
            bars=market['bars'][:at+1];window=proposals[key]['control']['window']
            xx=contour(bars[window['start']:min(at,window['end']+1)],side) if window else None
            if key in cache:
                row=cache[key];assert row['sha']==proposals[key]['sha']
                f=row['x'];vec=[f['shape_'+k] for k in keys]+[(STAGES if dim=='sf' else ORDER).get(f['v3_'+dim+'_grade'],-1) for dim in DIMS]
                ty=measure(bars,side)['facts']
            else:
                ff=case_features(market,at,side,keys);assert ff['sha']==proposals[key]['sha']
                vec=ff['vector'];ty=ff['ty']['facts']
            inputs[n,key]=(xx,np.asarray(vec,dtype=np.float32),ty)
    results=[];stats=defaultdict(Counter)
    for name,bundle in bundles.items():
        groups=set(bundle['train_clusters'])
        train={r['n'] for r in manifest if r['cluster'] in groups and r['split']=='development'}
        shape_heads={}
        for dim in ('lk','sf'):
            pairs=[]
            for c in cells:
                if c['dim']!=dim or c['n'] not in train:continue
                x=inputs[c['n'],f"{c['at']}_{c['side']}"][0]
                if x is not None:pairs.append((x,c['reference']))
            assert len({y for _,y in pairs})>=2
            clf=make_pipeline(StandardScaler(), LogisticRegression(C=.012,max_iter=750,random_state=711))
            shape_heads[dim]=clf.fit(*zip(*pairs))
        for m in manifest:
            n=m['n'];j=joints[n]
            if j['profile']!=name:continue
            assert m['cluster'] not in groups
            auto=f"{j['at']}_{j['side']}";origin={**j['given'],auto:j['grades']}
            tuned=defaultdict(dict)
            for key,old in origin.items():
                shape,v,ty=inputs[n,key]
                base={dim:probs(head,v) for dim,head in bundle['grades'].items()}
                grades={dim:str(max(dist,key=dist.get)) for dim,dist in base.items()}
                grades['dl']=old['dl']
                grades['ty']=str(bundle['ty'].predict([ty])[0])
                if grades['dn'] in ('A','S') and v[bundle['features'].index('body_advance')]<=0:
                    grades['dn']='待定'
                assert gated(grades)==old
                for arm in ('frozen','shape','combined'):
                    raw=dict(grades)
                    if arm!='frozen' and shape is not None:
                        for dim,head in shape_heads.items():
                            dist=probs(head,shape)
                            if arm=='combined':
                                dist={grade:(dist.get(grade,0)+base[dim].get(grade,0))*.5 for grade in sorted(set(dist)|set(base[dim]))}
                            raw[dim]=str(max(dist,key=dist.get))
                    tuned[arm][key]=gated(raw)
            for arm,grades in tuned.items():
                g=grades[auto]
                eligible=g['dl']=='S' and all(g[k] in ('A','S','B') for k in ('pt','lk')) and g['sf'] in ('1st','2nd')
                pred=j['v3']
                if eligible and j['confidence']>=j['threshold']:
                    pred=j['hypothesis']
                    if pred==LABELS['week'] and 'B' in (g['pt'],g['lk']):pred=LABELS['fortnight']
                if arm=='frozen':assert pred==j['capped']
                cohorts=['all',m['split']]+(['hard'] if n in hard else [])
                for scope in cohorts:
                    stats[arm+'/'+scope].update(cases=1,exact=int(pred==m['group']),
                        missed=int(pred==LABELS['other']!=m['group']),false=int(m['group']==LABELS['other']!=pred))
                for c in (v for v in cells if v['n']==n):
                    key=f"{c['at']}_{c['side']}";dim=c['dim'];hit=grades[key][dim]==c['reference']
                    prev=origin[key][dim]==c['reference']
                    for scope in (*cohorts,dim):
                        stats[arm+'/'+scope].update(cells=1,correct=int(hit),strict=int(hit and key==auto),
                            corrected=int(hit and not prev),regressed=int(prev and not hit))
                results.append(dict(n=n,profile=name,arm=arm,horizon=pred,grades=grades))
    assert len(results)==546
    assert stats['frozen/all']['correct']==412 and stats['frozen/all']['strict']==302
    save(trial/'同父窗多尺度形态回放.json',dict(stats=stats,rows=results))
    for arm in ('frozen','shape','combined'):print(arm,stats[arm+'/all'],stats[arm+'/validation'])
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    for k in ('study','source','trial'):parser.add_argument(k,type=Path)
    args=parser.parse_args();run(args.study,args.source,args.trial)
