"""Prior-release candidate learning: unannotated is not automatically false."""
import argparse
from collections import Counter,defaultdict
from pathlib import Path
import sys
from unittest.mock import patch
import joblib
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from .audit import read,save
from .contracts import digest,score_case
from .facts import plain
from .research_runtime import load,predict
from .lk_prelaunch import FixedGrade

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from v5_release_stage_trial import features,threshold
import v5_joint_replay as joint


def training_rows(charts):
    positive=[];negative=[]
    for r in charts:
        if not r['runs']:continue
        if r['stage']=='1st':negative.append([v[2] for v in r['runs']])
        elif r['targets']:
            rows=[v[2] for v in r['runs'] if any(abs(v[0]-a)<=3 and abs(v[1]-b)<=3 for a,b in r['targets'])]
            if rows:positive.append(rows)
    if not positive or not negative:return [],[],[]
    X=[];y=[];w=[];total=len(positive)+len(negative)
    for label,group in [(True,positive),(False,negative)]:
        for rows in group:
            X.extend(rows);y.extend([label]*len(rows));w.extend([total*.5/len(group)/len(rows)]*len(rows))
    return X,y,w


def fit(charts):
    X,y,w=training_rows(charts)
    if not X:return None
    model=make_pipeline(StandardScaler(),LogisticRegression(C=.3,max_iter=400))
    return model.fit(X,y,logisticregression__sample_weight=w)


def score(model,observation):
    if model is None or not observation['runs']:return None,None
    p=model.predict_proba([v[2] for v in observation['runs']])[:,1];i=int(np.argmax(p))
    return float(p[i]),observation['runs'][i][:2]


def run(study,source,out):
    dest=out/'SF候选保留未知';spec=read(dest/'spec.json')
    meta=read(study/'manifest.json');by={m['n']:m for m in meta};data=read(source/'读图行情.json')
    profiles=read(study/'learned-events.json');all_cells=read(study/'full-visits-cells.json')
    cells={c['n']:c for c in all_cells if c['dim']=='sf'}
    named=read(out/'SF证据分层/named_release_ledger.json')['records'];targets=defaultdict(list)
    for r in named:targets[r['n']].append(r['span'])
    targets[103].append([560,564])
    observed={};charts=[]
    for n,c in cells.items():
        r=features(data[str(n)],c['at'],c['side']);assert r['sha']==c['input_sha']
        observed[n]=r
        charts.append(dict(n=n,cluster=by[n]['cluster'],split=by[n]['split'],stage=c['reference'],
                           targets=targets[n],runs=r['runs']))
    save(dest/'observed_candidates.json',plain(observed))
    heads={};cutoffs={};fitted={};pred={}
    for name in sorted({r['profile'] for r in profiles.values()}):
        groups=set(read(study/'profiles-visits'/f'{name}.json')['train_clusters'])
        eligible=[r for r in charts if r['split']=='development' and r['cluster'] in groups]
        subgroups=sorted({r['cluster'] for r in eligible});inner=[]
        for i in range(4):
            excluded=set(subgroups[i::4])
            if not excluded:continue
            head=fit([r for r in eligible if r['cluster'] not in excluded])
            for r in eligible:
                if r['cluster'] not in excluded or r['stage'] not in ('1st','2nd'):continue
                value,_=score(head,observed[r['n']])
                if value is not None:inner.append((value,r['stage'],r['cluster']))
        cutoff,net=threshold(inner);head=fit(eligible);heads[name]=head;cutoffs[name]=cutoff
        X,y,w=training_rows(eligible)
        fitted[name]=dict(cutoff=cutoff,inner_net=net,inner_count=len(inner),candidate_training_count=len(X),
            positive_candidates=sum(y),negative_candidates=len(y)-sum(y),train_clusters=sorted(groups))
        joblib.dump(dict(model=head,threshold=cutoff,train_clusters=sorted(groups),spec_sha=digest(spec)),dest/f'{name}.joblib')
        for r in charts:
            n=r['n']
            if profiles[str(n)]['profile']!=name:continue
            assert r['cluster'] not in groups
            value,span=score(head,observed[n]);stage='1st' if cutoff is not None and value is not None and value<=cutoff else '2nd'
            pred[n]=dict(stage=stage,score=value,span=span,cutoff=cutoff,profile=name)
    save(dest/'raw_predictions.json',pred);stats=defaultdict(Counter);changes=[]
    for n,c in cells.items():
        r=pred[n];x=c['reference']=='2nd';y=c['reference']==r['stage']
        for scope in ('all',by[n]['split'],c['reference']):
            z=stats[scope];z.update(total=1,old_correct=int(x),new_correct=int(y),gain=int(y and not x),loss=int(x and not y))
            z['predicted_'+r['stage']]+=1
        if r['stage']!='2nd':changes.append(dict(n=n,split=by[n]['split'],reference=c['reference'],**r))
    proceed=stats['development']['new_correct']>stats['development']['old_correct'] and stats['validation']['new_correct']>=stats['validation']['old_correct']
    save(dest/'raw_score.json',dict(stats=stats,changes=changes,fits=fitted,automatic_integration=proceed));print('raw',dict(stats),flush=True)
    if not proceed:return
    control=read(out/'active_research_control.json');baseline=read(Path(control['predictions']))
    bundles={name:load(study,name) for name in heads};new={};memo={};pure_score=joint.score_entry
    active_stage='2nd'
    def wrapped(record,bundle,dl_override=None):
        old=pure_score(record,bundle,dl_override)
        if old['sf']!='2nd' or active_stage!='1st':return old
        altered={**bundle,'grades':{**bundle['grades'],'sf':FixedGrade('1st')}}
        return pure_score(record,altered,dl_override)
    with patch.object(joint,'score_entry',wrapped):
        for m in meta:
            n=m['n'];b=baseline[str(n)];name=profiles[str(n)]['profile']
            obs=features(data[str(n)],b['bar'],b['direction']);value,span=score(heads[name],obs)
            active_stage='1st' if cutoffs[name] is not None and value is not None and value<=cutoffs[name] else '2nd'
            if active_stage=='1st' and b['grades']['sf']=='2nd':
                a=predict(dict(dataset=data[str(n)],sha256=m['sha']),bundles[name])
                assert (a['bar'],a['direction'])==(b['bar'],b['direction'])
                new[str(n)]=dict(bar=a['bar'],direction=a['direction'],grades=a['grades'],group=a['research_horizon'],replayed=True)
            else:new[str(n)]={**b,'replayed':False}
            if len(new)%40==0:save(dest/'partial_automatic_predictions.json',new);print('processed',len(new),flush=True)
    save(dest/'automatic_predictions.json',new);totals=defaultdict(Counter);rows=[]
    for m in meta:
        n=m['n'];cs=[c for c in all_cells if c['n']==n];b=baseline[str(n)];a=new[str(n)]
        x=score_case(b,cs);y=score_case(a,cs)
        for scope in ('all',m['split']):totals[scope].update(cases=1,cells=len(cs),old_exact=int(x['exact']),new_exact=int(y['exact']),
            old_flat=x['correct'],new_flat=y['correct'],old_group=int(b['group']==m['group']),new_group=int(a['group']==m['group']),
            gain=int(y['exact'] and not x['exact']),loss=int(x['exact'] and not y['exact']),reused=int(not a['replayed']))
        if a['grades']!=b['grades'] or a['group']!=b['group']:rows.append(dict(n=n,split=m['split'],old=b,new=a,old_exact=x['exact'],new_exact=y['exact']))
    assert [totals['all'][k] for k in ('old_exact','old_flat','old_group')]==control['scores']
    save(dest/'automatic_score.json',dict(stats=totals,changes=rows));print(dict(totals),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('study','source','out'):p.add_argument(arg,type=Path)
    run(**vars(p.parse_args()))
