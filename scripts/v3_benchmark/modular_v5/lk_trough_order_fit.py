"""Five matched AB16 fits and sealed decisions; original AB15/C15 retained."""
import argparse
from collections import Counter
from pathlib import Path
import joblib
import numpy as np
from sklearn.base import clone
from .audit import read,save
from .contracts import Context,ModuleResult,digest
from .parent_count_fit import sha
from .clock_body_benchmark import stable
from .clock_cohort_coverage import clock_layers
from .research_runtime_v14 import load
from .lk_partial import FEATURES as ORIGINAL
from .lk_trough_order import FEATURES
from .lk_trough_order_collect import DEST
from .lk_trough_order_runtime import BoundOrderHead,install
from .lk_ab_partial_runtime import evaluate,pick
from .lk_c_evidence import should_veto


def run(study,source,out):
    dest=out/DEST;spec=read(dest/'fit_spec.json');spec_sha=digest(spec)
    def verify():
        for p,h in spec['frozen_sha256'].items():assert sha(p)==h,p
    verify()
    assert read(dest/'collection_complete.json')['all_dependencies_exact']
    training=read(dest/'training_observations.json');runtime=read(dest/'runtime_observations.json')
    original_design=read(out/'LK当前市场AB部分观测对照/training_designs.json')['partial15']
    oldproof=read(out/'LK头前后中心分级2x2/fit_verification.json')
    inner={r['path']:r for r in read(out/'LK独立C训练父窗对齐/nested_selector_receipts.json')}
    meta=read(study/'manifest.json');by={m['n']:m for m in meta}
    market=read(source/'读图行情.json');profiles=read(study/'learned-events.json')
    ctl=read(out/'active_research_control.json');points=read(Path(ctl['context_receipts']))['records']
    bundles={name:load(study,name) for name in training}
    models={};manifest={};fits={};design={}
    for name,rows in training.items():
        layers=clock_layers(bundles[name].previous.previous);b8=layers[3];b7=layers[4]
        old=b8.AB_model;allowed=set(layers[-1].original[0]['train_clusters'])
        original_rows=original_design[name]
        assert len(rows)==len(original_rows)
        X=[];Z=[];y=[]
        for r,prior in zip(rows,original_rows):
            assert (r['n'],r['at'],r['side'],r['input_sha'],r['selector_path'])==tuple(
                prior[k] for k in ('n','at','side','input_sha','selector_path'))
            assert by[r['n']]['split']=='development' and r['cluster'] in allowed
            assert sha(r['selector_path'])==inner[r['selector_path']]['sha256']
            assert inner[r['selector_path']]['blocked']==r['cluster']
            assert set(inner[r['selector_path']]['train_clusters'])==allowed-{r['cluster']}
            result=r['result'];facts=result['facts']['observation']['facts']
            assert tuple(facts)==FEATURES and result['grade'] is None
            assert {k:facts[k] for k in ORIGINAL}==prior['market_observation']['facts']
            X.append([facts[k] for k in ORIGINAL])
            Z.append([np.nan if facts[k] is None else facts[k] for k in FEATURES])
            y.append(prior['reference_lk'])
        X=np.asarray(X);Z=np.asarray(Z)
        proof=oldproof[name+'/AB']
        assert proof['old_control']=='original_AB_128trees_scaler_probabilities_exact'
        assert digest(X.tolist())==proof['X15_sha'] and digest(y)==proof['targets_sha']
        np.testing.assert_array_equal(X,Z[:,:15])
        path=dest/'models'/f'{name}.joblib'
        if path.exists():
            saved=joblib.load(path);assert saved['spec_sha']==spec_sha;model=saved['model']
        else:
            model=clone(old).fit(Z,y)
            saved=dict(model=model,features=list(FEATURES),target='A_vs_B',
                       train_clusters=sorted(allowed),spec_sha=spec_sha,
                       missing='NativeNaN training; original15 runtime fallback')
            path.parent.mkdir(parents=True,exist_ok=True)
            temp=path.with_suffix('.tmp');joblib.dump(saved,temp);temp.replace(path)
        for a,b in zip(model,old):assert a.get_params()==b.get_params()
        assert model.n_features_in_==16 and old.n_features_in_==15
        np.testing.assert_array_equal(model.classes_,old.classes_)
        for field in ('mean_','var_','scale_'):
            np.testing.assert_allclose(getattr(model[0],field)[:15],getattr(old[0],field),rtol=1e-12,atol=1e-12)
        models[name]=model;manifest[name]=dict(path=str(path),sha256=sha(path),train_clusters=sorted(allowed))
        fits[name]=dict(rows=len(y),classes=Counter(y),new_columns=16,
            missing_added_column=int(np.isnan(Z[:,15]).sum()),original15_bit_exact=True,
            old128tree_control_proof_reused=True,old_AB_refitted=False,
            original128tree_parameters_exact=True,first15_scaler_columns_match1e12=True,C_model_changed=False)
        design[name]=dict(X15_sha=digest(X.tolist()),X16_sha=digest(stable(Z)),targets_sha=digest(y),
                          case_order=[r['n'] for r in rows])
        save(dest/'model_manifest.json',manifest);save(dest/'fit_verification.json',fits)
        save(dest/'fit_training_designs.json',design)
        # Only AB was replaced, with identical lower C bundle and clock objects.
        changed=install(bundles[name],model,{})
        after=clock_layers(changed.previous.previous)
        assert after[3].previous is b8.previous and after[4] is b7
        assert after[1].clock_head is layers[1].clock_head
        print('trough fit',name,len(y),'missing',int(np.isnan(Z[:,15]).sum()),flush=True)
    choices={};checks=Counter()
    for key,p in points.items():
        n=key.split('/')[0];name=profiles[n]['profile'];bundle=bundles[name]
        layers=clock_layers(bundle.previous.previous);old=layers[3].AB_model
        assert by[int(n)]['cluster'] not in manifest[name]['train_clusters']
        result=ModuleResult(**runtime[key]);ctx=Context.freeze(market[n],p['at'],p['side'])
        result.validate(ctx);assert digest(ctx.dataset)==p['input_sha']
        state=dict(result=result,old_observation=p['lk_AB15_observation'],context_key=ctx.key)
        baseline=evaluate(p['lk_AB15_observation'],old,'partial15')
        assert baseline==p['lk_AB15_evidence'];raw=p['raw_heads']['lk']
        prior=pick(baseline,raw);prior='C' if should_veto({'lk':prior},p['lk_C_evidence']) else prior
        prior='不适用' if p['grades']['dl']!='S' else prior
        assert prior==p['grades']['lk'];checks['original_current_LK_branches_exact']+=1
        candidate=evaluate(p['lk_AB15_observation'],BoundOrderHead(models[name],old,state),'partial15')
        hook=pick(candidate,raw);veto=should_veto({'lk':hook},p['lk_C_evidence'])
        new='C' if veto else hook;new='不适用' if p['grades']['dl']!='S' else new
        choices[key]=dict(input_sha=p['input_sha'],AB=candidate,C=p['lk_C_evidence'],
             raw_compatibility_hook=raw,new_AB_hook=hook,C_veto=veto,
             old_LK=prior,new_LK=new,same_LK=new==prior,
             order_status=result.status,order_value=result.facts['value'])
    save(dest/'sealed_context_choices.json',choices);save(dest/'split_controls.json',checks)
    verify()
    save(dest/'fit_complete.json',dict(spec_sha=spec_sha,all_dependencies_exact=True,
         new_AB_models=5,old_AB_models_refitted=0,C_models_changed=0,
         original241_LK_branches_exact=True,all241_choices_sealed=True,
         changed_context_branches=sum(not c['same_LK'] for c in choices.values()),
         full_automatic_required=True))
    print('trough choices',sum(not c['same_LK'] for c in choices.values()),'of',len(choices),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    for arg in ('study','source','out'):parser.add_argument('--'+arg,type=Path,required=True)
    run(**vars(parser.parse_args()))
