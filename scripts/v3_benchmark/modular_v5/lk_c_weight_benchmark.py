"""Change only C-class weighting; preserve facts, targets and confidence policy."""
import argparse
from pathlib import Path
from collections import Counter,defaultdict
import hashlib
import joblib
import numpy as np
from sklearn.base import clone
from .audit import read,save
from .contracts import digest,score_case
from .research_runtime_v5 import load,VERSION
from .lk_partial import FEATURES
from .lk_c_evidence import evaluate,should_veto,THRESHOLD
from .lk_c_runtime import predict


def run(study,source,out):
    dest=out/'LK独立C经验先验对照';spec=read(dest/'spec.json');assert spec['threshold']==THRESHOLD
    for path,h in spec['frozen_sha256'].items():assert hashlib.sha256(Path(path).read_bytes()).hexdigest()==h
    ctl=read(out/'active_research_control.json');assert ctl['variant']==VERSION and ctl['scores']==[51,312,128]
    meta=read(study/'manifest.json');by={m['n']:m for m in meta};market=read(source/'读图行情.json');profiles=read(study/'learned-events.json');names=sorted({p['profile'] for p in profiles.values()});bundles={n:load(study,n) for n in names};design=read(out/'LK独立C否决输入盘点/training_designs.json');inputs=read(out/'LK独立C否决输入盘点/current_context_inputs.json')['records'];points=read(Path(ctl['context_receipts']))['records'];heads={};fits={}
    assert design['features']==list(FEATURES)
    for name,b in bundles.items():
        old=joblib.load(out/f'LK独立C否决固定验证/{name}.joblib');assert old['features']==list(FEATURES);rows=design['profiles'][name];assert all(r['cluster'] in old['train_clusters'] and by[r['n']]['split']=='development' for r in rows);X=[list(r['observation']['facts'].values()) for r in rows];y=[r['target_C'] for r in rows];path=dest/f'{name}.joblib'
        if path.exists():
            saved=joblib.load(path);assert saved['spec_sha']==digest(spec);head=saved['model']
        else:
            head=clone(old['model']).set_params(logisticregression__class_weight=None).fit(X,y);joblib.dump(dict(model=head,features=list(FEATURES),train_clusters=old['train_clusters'],spec_sha=digest(spec),target='C_vs_nonC'),path)
        for field in ('mean_','var_','scale_'):np.testing.assert_array_equal(getattr(old['model'][0],field),getattr(head[0],field))
        a=old['model'][-1].get_params();z=head[-1].get_params();assert a.pop('class_weight')=='balanced' and z.pop('class_weight') is None and a==z
        heads[name]=head;fits[name]=dict(rows=len(rows),C=sum(y),nonC=len(y)-sum(y),empirical_C_fraction=sum(y)/len(y),input_features_identical=True,scaler_exact=True,only_parameter_change='class_weight balanced -> None');print('fit',name,fits[name],flush=True)
    save(dest/'fit_verification.json',fits);cells=read(study/'full-visits-cells.json');given=defaultdict(Counter);given_rows=[]
    for c in cells:
        if c['dim']!='lk':continue
        n=c['n'];name=profiles[str(n)]['profile'];assert by[n]['cluster'] not in bundles[name].previous.original[0]['train_clusters'];key=f"{n}/{c['at']}_{c['side']}";p=points[key];e=evaluate(inputs[key],heads[name]);actual=c['reference']=='C';confirmed=e['confirmed_C'];old=p['grades']['lk'];new='C' if should_veto(p['grades'],e) else old
        for scope in ('all',by[n]['split']):given[scope].update(cases=1,available=e['status']=='measured',C_reference=actual,C_confirmed=confirmed,true_C=actual and confirmed,false_C=not actual and confirmed,unconfirmed_C=actual and not confirmed,old_assembled_LK_correct=old==c['reference'],new_LK_candidate_correct=new==c['reference'])
        given_rows.append(dict(n=n,split=by[n]['split'],reference=c['reference'],evidence=e,old=old,new=new))
    save(dest/'given_C_score.json',dict(stats=given,rows=given_rows,scope='Supplied-clock C evidence and conditional LK candidate only, not automatic acceptance'));print('given',dict(given),flush=True)
    base=read(Path(ctl['predictions']));balanced=read(out/'LK独立C否决固定验证/automatic_predictions.json');balanced_choices=read(out/'LK独立C否决固定验证/automatic_C_decisions.json');choices={}
    for m in meta:
        n=m['n'];key=str(n);b=base[key];point_key=f"{n}/{b['bar']}_{b['direction']}";e=evaluate(inputs[point_key],heads[profiles[key]['profile']]);choices[key]=dict(evidence=e,primary_hook=points[point_key]['initial_assembly']['lk'],veto=should_veto(points[point_key]['initial_assembly'],e))
    save(dest/'automatic_C_decisions.json',choices);print('sealed C vetoes',sum(c['veto'] for c in choices.values()),flush=True)
    path=dest/'partial_automatic_predictions.json';pred=read(path) if path.exists() else {};sentinel=any(r.get('unchanged_sentinel') for r in pred.values())
    for m in meta:
        n=m['n'];key=str(n)
        if key in pred:continue
        b=base[key];c=choices[key];reuse='primary51_no_veto' if not c['veto'] else ('balanced_actual_C_branch' if balanced_choices[key]['veto'] else None);check=not c['veto'] and not sentinel
        if reuse and not check:pred[key]={**(b if reuse=='primary51_no_veto' else balanced[key]),'replayed':False,'reused_from':reuse}
        else:
            name=profiles[key]['profile'];r=predict(dict(dataset=market[key],sha256=m['sha']),bundles[name],heads[name]);assert (r['bar'],r['direction'])==(b['bar'],b['direction']);e=r['lk_C_input_calls'][0]['evidence'];assert e['confirmed_C']==c['evidence']['confirmed_C']
            if e['probability_C'] is not None:assert abs(e['probability_C']-c['evidence']['probability_C'])<1e-10
            if c['veto'] and r['grades']['dl']=='S':assert r['grades']['lk']=='C' and all(r['grades'][k]=='不适用' for k in ['sf','ty','dn'])
            if check:assert (r['grades'],r['research_horizon'])==(b['grades'],b['group']);sentinel=True
            pred[key]=dict(bar=r['bar'],direction=r['direction'],grades=r['grades'],group=r['research_horizon'],replayed=True,lk_C_input_calls=r['lk_C_input_calls'],unchanged_sentinel=check);print('full inference',n,'C',c['evidence']['probability_C'],'veto',c['veto'],flush=True)
        save(path,pred)
    save(dest/'automatic_predictions.json',pred);totals=defaultdict(Counter);changes=[];dims=defaultdict(Counter);groups=defaultdict(Counter)
    for m in meta:
        n=m['n'];key=str(n);cs=[c for c in cells if c['n']==n];b=base[key];a=pred[key];bal=balanced[key];x=score_case(b,cs);y=score_case(a,cs);z=score_case(bal,cs)
        for scope in ('all',m['split']):totals[scope].update(cases=1,cells=len(cs),old_exact=x['exact'],new_exact=y['exact'],old_flat=x['correct'],new_flat=y['correct'],old_group=b['group']==m['group'],new_group=a['group']==m['group'],gain=y['exact'] and not x['exact'],loss=x['exact'] and not y['exact'],balanced_exact=z['exact'],balanced_flat=z['correct'],balanced_group=bal['group']==m['group'],vs_balanced_gain=y['exact'] and not z['exact'],vs_balanced_loss=z['exact'] and not y['exact'],reused=not a['replayed'])
        for c in cs:dims[c['dim']].update(total=1,correct=(a['bar'],a['direction'],a['grades'][c['dim']])==(c['at'],c['side'],c['reference']))
        groups[m['group']].update(total=1,correct=a['group']==m['group'])
        if (b['grades'],b['group'])!=(a['grades'],a['group']):changes.append(dict(n=n,split=m['split'],cluster=m['cluster'],old=b,new=a,old_exact=x['exact'],new_exact=y['exact']))
    assert [totals['all'][k] for k in ('old_exact','old_flat','old_group')]==ctl['scores'];save(dest/'automatic_score.json',dict(stats=totals,dimensions=dims,groups=groups,changes=changes,unscored_items=491));print('automatic',dict(totals),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('study','source','out'):p.add_argument(arg,type=Path)
    run(**vars(p.parse_args()))
