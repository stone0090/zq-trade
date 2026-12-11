"""Assemble the frozen, source-disjoint heads and run a single automatic path per chart."""
import argparse
from collections import Counter, defaultdict
from pathlib import Path

import joblib
import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from evaluate_v3_frozen import LABELS,analyze,classify,fingerprint,read,save
from v3_entry_benchmark import features
from v3_entry_events import DIMS,ORDER,STAGES,gated,measure_entry,measure_repeated_tests
from v3_event_locator import proposals
from v5_attention_confidence import choices,train as train_attention
from v5_observation_path import evidence
from v5_terminal_span import measure


def case_features(ds,at,side,keys):
    bars=ds['bars'][:at+1]
    prefix={**ds,'bars':bars,'cutoff':bars[-1]['time']}
    sha=fingerprint(prefix)
    original=analyze(dict(dataset=prefix,sha256=sha),side)
    f,_=features(bars,side,original['structure']['main'])
    f.update(measure_entry(bars,side));f.update(measure_repeated_tests(bars,side))
    return dict(sha=sha,vector=[f[k] for k in keys]+[
        (STAGES if d=='sf' else ORDER).get(original['grades'][d+'_grade'],-1) for d in DIMS],
        ty=measure(bars,side))


def score_entry(record,bundle,dl_override=None):
    v=np.asarray(record['vector'],dtype=np.float32)
    g={d:str(head.predict([v])[0]) for d,head in bundle['grades'].items()}
    fs=bundle['features']
    if max(v[fs.index(k)] for k in ('v3_count','w32_count','w64_count','w96_count'))<90:g['dl']='C'
    if g['dn'] in ('A','S') and v[fs.index('body_advance')]<=0:g['dn']='待定'
    g['ty']=str(bundle['ty'].predict([record['ty']['facts']])[0])
    if dl_override is not None:g['dl']=dl_override
    return gated(g)


def predict(snapshot,bundle):
    """Market data and a trained bundle only. No GT notes, expected timestamp or split."""
    ds=snapshot['dataset']
    if fingerprint(ds)!=snapshot['sha256']:raise ValueError('Frozen market hash mismatch')
    coords,values=proposals(ds)
    index=int(np.argmax(bundle['locator'].predict_proba(values)[:,1]))
    at,side,*_=coords[index]
    f=case_features(ds,at,side,bundle['features']);g=score_entry(f,bundle)
    end=analyze(snapshot,'auto')
    end_class=LABELS[classify(end['grades'],end.get('components'))[0]]
    signal=evidence(ds['bars'],at,side)
    proposed,confidence=choices(bundle['attention'],signal)
    allowed=g['dl']=='S' and all(g[d] in ('S','A','B') for d in ('pt','lk')) and g['sf'] in ('1st','2nd')
    marginal='B' in (g['pt'],g['lk'])
    bounded=LABELS['fortnight'] if marginal and proposed==LABELS['week'] else proposed
    watch_model=bundle['attention'][0]
    watch_probability=float(watch_model.predict_proba([signal])[0][list(watch_model.classes_).index(True)])
    joint_confidence=watch_probability if marginal and bounded==LABELS['fortnight'] else confidence
    retained=allowed and joint_confidence>=bundle['threshold']
    conservative=bounded if retained else end_class
    capped_active=allowed and confidence>=bundle['threshold']
    horizon=bounded if capped_active else end_class
    if capped_active and horizon==LABELS['week']:
        assert all(g[d] in ('S','A') for d in ('pt','lk'))
    if retained and conservative==LABELS['week']:
        assert g['pt'] in ('S','A') and g['lk'] in ('S','A')
    return dict(source=snapshot['sha256'],at=at,side=side,entry_sha=f['sha'],grades=g,
                ty_candidate=f['ty']['span'],launch=f['ty']['launch'],v3=end_class,hypothesis=proposed,
                bounded=bounded,watch_probability=watch_probability,confidence=confidence,gate=allowed,
                threshold=bundle['threshold'],adaptive_confidence=joint_confidence,horizon=horizon,
                horizon_source='located_event_to_close' if capped_active else 'v3_at_close',
                adaptive_source='located_event_to_close' if retained else 'v3_at_close',
                guarded=bounded if allowed else end_class,
                capped=horizon,
                conservative=conservative)


def build(study,trial,source,out):
    manifest=read(study/'manifest.json');cells=read(study/'full-visits-cells.json')
    ds=read(source/'读图行情.json');by_n={r['n']:r for r in manifest}
    profiles={p.stem:read(p) for p in (study/'profiles-visits').glob('*.json')}
    events=read(study/'learned-events.json')
    old={r['n']:r for r in (read(p) for p in (study/'entries').glob('*.json'))}
    market={};labels=defaultdict(dict);new_clock={c['n']:c for c in cells if c['dim']=='dl'}
    keys=profiles['development']['features']
    for r in manifest:
        n=r['n'];source=ds[str(n)];assert fingerprint(source)==r['sha']
        cached=read(study/f'V5/features/{n:03}.json')
        for c in [c for c in cells if c['n']==n]:
            key=f"{c['at']}_{c['side']}"
            rec=cached['entries'][key];assert rec['sha']==c['input_sha']
            labels[n,key][c['dim']]=c['reference']
            if (n,key) not in market:
                x=rec['x'];market[n,key]=dict(sha=rec['sha'],vector=[x['shape_'+k] for k in keys]+[
                    (STAGES if d=='sf' else ORDER).get(x['v3_'+d+'_grade'],-1) for d in DIMS],
                    ty=measure(source['bars'][:c['at']+1],c['side']))
    refs={r['n']:proposals(ds[str(r['n'])]) for r in manifest}
    confidence=read(trial/'末端可信度验证.json')['gates']
    records={};given={};out.mkdir(exist_ok=True,parents=True)
    truth_ty={r['n']:r for r in cells if r['dim']=='ty'}
    for name,p in profiles.items():
        groups=set(p['train_clusters'])
        tr=[r for r in manifest if r['cluster'] in groups and r['split']=='development']
        allowed={r['n'] for r in tr}
        trainkeys=sorted((n,k) for n,k in labels if n in allowed)
        heads={}
        for d in ('dl','pt','lk','sf','dn'):
            used=[key for key in trainkeys if d in labels[key]]
            heads[d]=RandomForestClassifier(n_estimators=120,max_depth=3,min_samples_leaf=5,random_state=711,
                n_jobs=1,class_weight='balanced_subsample' if d=='dl' else None).fit(
                    np.asarray([market[key]['vector'] for key in used],dtype=np.float32),[labels[key][d] for key in used])
        ty_model=make_pipeline(StandardScaler(),LogisticRegression(C=.08,max_iter=500))
        ty_tr=[truth_ty[r['n']] for r in tr if r['n'] in truth_ty]
        ty_model.fit([market[c['n'],f"{c['at']}_{c['side']}"]['ty']['facts'] for c in ty_tr],[c['reference'] for c in ty_tr])
        xs=[];ys=[];weights=[]
        for n,r in old.items():
            if n not in allowed:continue
            coords,x=refs[n];y=np.array([i==r['endpoint'] and s==r['side'] for i,s,*_ in coords])
            if not y.any():continue
            xs.extend(x);ys.extend(y);weights.extend(np.where(y,1,1/max(1,sum(~y))))
        locator=HistGradientBoostingClassifier(max_iter=65,max_leaf_nodes=7,min_samples_leaf=18,l2_regularization=1,
                                             random_state=711,early_stopping=False).fit(xs,ys,sample_weight=weights)
        attention=train_attention([dict(given=evidence(ds[str(n)]['bars'],new_clock[n]['at'],new_clock[n]['side']),
                                       truth=by_n[n]['group']) for n in [r['n'] for r in tr]])
        bundle=dict(features=keys,grades=heads,ty=ty_model,locator=locator,attention=attention,
                    threshold=confidence[name]['threshold'],train_clusters=sorted(groups))
        joblib.dump(bundle,out/f'{name}.joblib',compress=3)
        for r in manifest:
            n=r['n']
            if events[str(n)]['profile']!=name:continue
            assert r['cluster'] not in groups
            snapshot=dict(dataset=ds[str(n)],sha256=r['sha'])
            result=predict(snapshot,bundle)
            result['profile']=name;records[n]=result
            for key in [k for k in labels if k[0]==n]:
                given[key]=score_entry(market[key],bundle)
            save(out/f'predictions/{n:03}.json',dict(**result,given={k:given[n,k] for no,k in given if no==n}))
    stats=defaultdict(Counter);hard={r['n'] for r in read(trial/'完整性与分层.json')['cases'] if r['hard']}
    assert len(records)==182 and len(hard)==27
    for r in manifest:
        n=r['n'];pred=records[n];actual=r['group'];none=LABELS['other']
        for key in ('all',r['split'],*(['hard'] if n in hard else [])):
            counter=stats[key];counter['cases']+=1
            counter['locator_parity']+=events[str(n)]['event'][:2]==[pred['at'],pred['side']]
            for a in ('conservative','capped','guarded','v3'):
                v=pred[a]
                counter[a+'_exact']+=v==actual
                counter[a+'_false']+=actual==none!=v
                counter[a+'_miss']+=actual!=none==v
                counter[a+'_'+actual]+=v==actual
        for c in [c for c in cells if c['n']==n]:
            key=f"{c['at']}_{c['side']}";d=c['dim'];hit=given[n,key][d]==c['reference']
            clock=[c['at'],c['side']]==[pred['at'],pred['side']]
            if clock:assert given[n,key]==pred['grades'] and pred['entry_sha']==c['input_sha']
            for split in ('all',r['split'],d,*(['hard'] if n in hard else [])):
                stats[split].update(dict(cells=1,given=int(hit),strict=int(clock and hit),located=int(clock)))
    save(out/'summary.json',stats)
    print({k:dict(stats[k]) for k in ('all','validation','hard')},flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    sub=p.add_subparsers(dest='action',required=True)
    b=sub.add_parser('benchmark')
    for k in ('study','trial','source','out'):b.add_argument(k,type=Path)
    q=sub.add_parser('predict')
    q.add_argument('bundle',type=Path);q.add_argument('snapshot',type=Path)
    a=p.parse_args()
    if a.action=='benchmark':build(a.study,a.trial,a.source,a.out)
    else:
        import json
        print(json.dumps(predict(read(a.snapshot),joblib.load(a.bundle)),ensure_ascii=False))
