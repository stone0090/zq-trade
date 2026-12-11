"""Original current-distance17 readout, same cohorts/targets/weights/params."""
import argparse,time
from pathlib import Path
import joblib,numpy as np
from sklearn.base import clone
from .audit import read,save
from .contracts import digest
from .parent_count_fit import sha
from .reaction_history_benchmark import DEST
from .reaction_history_source import ARMS
from .reaction_history_runtime import SourceClockFacts
from .clock_body_benchmark import stable
from .research_runtime_v14 import load
from .clock_cohort_coverage import clock_layers
from .clock_measured_gate import choose
from .parent_evidence_clock_cache import CachedClockFacts


def run(study,source,out):
    dest=out/DEST;spec=read(dest/'fit_spec.json');spec_sha=digest(spec)
    def verify():
        for p,h in spec['frozen_sha256'].items():assert sha(p)==h,p
    verify();assert read(dest/'source_complete.json')['baseline15001pricefacts_exact'];meta=read(study/'manifest.json');by={m['n']:m for m in meta};profiles=read(study/'learned-events.json');market=read(source/'读图行情.json');design=read(out/'入口连续外收单特征/training_designs.json');old_design=read(out/'入口几何反应价距离_单位化并列/training_designs.json');old_controls=read(out/'定位同图成对17列排序/original_controls.json');oldchoices=read(out/'当前定位覆盖与排序复核/sealed_market_choices.json');cache=CachedClockFacts.from_files(out);sources={arm:SourceClockFacts.from_files(out,arm) for arm in ARMS};data={}
    for m in meta:
        n=str(m['n']);ds=market[n];r=cache.rows[m['sha']];coords=r['coords'];X=r['original16'];original=cache.enrich(ds,coords,X);matrices={arm:s.enrich(ds,coords,X) for arm,s in sources.items()};np.testing.assert_array_equal(matrices['original'],original);data[n]=(coords,X,matrices)
    bundles={name:load(study,name) for name in design};manifest={arm:{} for arm in ARMS};fits={};training={};heads={arm:{} for arm in ARMS};base_order={}
    for name,rows in design.items():
        layers=clock_layers(bundles[name].previous.previous);old=layers[1].clock_head;allowed=set(layers[-1].original[0]['train_clusters']);c=old_controls[name];assert c['all65_trees_exact'] and c['all_training_and15001_market_probabilities_exact'];assert sha(c['replica_path'])==c['replica_sha'];replica=joblib.load(c['replica_path'])['model'];assert old.get_params()==replica.get_params()
        for left,right in zip(old._predictors,replica._predictors):np.testing.assert_array_equal(left[0].nodes,right[0].nodes)
        oldpath=out/'入口几何反应价距离_单位化并列'/f'{name}.joblib';assert str(oldpath) in read(out/'active_research_control.json')['fitted_models'];heads['original'][name]=old;manifest['original'][name]=dict(path=str(oldpath),sha256=sha(oldpath),train_clusters=sorted(allowed),reused_completed_model=True);XX={arm:[] for arm in ARMS};y=[];w=[]
        for r in rows:
            m=by[r['n']];assert m['split']=='development' and m['cluster']==r['source'] and m['cluster'] in allowed and r['input_sha']==m['sha'];coords,X,Z=data[str(r['n'])];assert coords==r['coords']
            for arm in ARMS:XX[arm].extend(Z[arm])
            y.extend(r['targets']);w.extend(r['weights'])
        order=[r['n'] for r in rows];oldspec=old_design[name];original=np.asarray(XX['original']);assert (order,digest(stable(original)),digest(y),digest(w))==(oldspec['original_training_order'],oldspec['new17_sha'],oldspec['targets_sha'],oldspec['sample_weights_sha']);base_order[name]=order
        for arm in ARMS:
            X=np.asarray(XX[arm]);np.testing.assert_array_equal(X[:,:16],original[:,:16]);assert not np.isinf(X).any()
            if arm=='original':continue
            p=dest/arm/'models'/f'{name}.joblib'
            if p.exists():saved=joblib.load(p);assert saved['spec_sha']==spec_sha;model=saved['model']
            else:
                start=time.perf_counter();model=clone(old).fit(X,y,sample_weight=w);saved=dict(model=model,arm=arm,spec_sha=spec_sha,train_clusters=sorted(allowed),readout='current_only_original_signed_price_distance_no_carry_no_age',fit_seconds=time.perf_counter()-start);p.parent.mkdir(parents=True,exist_ok=True);tmp=p.with_suffix('.tmp');joblib.dump(saved,tmp);tmp.replace(p)
            assert model.get_params()==old.get_params() and model.n_features_in_==17 and model.n_iter_==old.n_iter_==65;np.testing.assert_array_equal(model.classes_,old.classes_);heads[arm][name]=model;manifest[arm][name]=dict(path=str(p),sha256=sha(p),train_clusters=sorted(allowed));fits[arm+'/'+name]=dict(cases=len(rows),rows=len(y),old16_bit_exact=True,same_y_weights_order=True,parameters65_iterations_exact=True,fit_seconds=saved['fit_seconds']);training[arm+'/'+name]=dict(X17_sha=digest(stable(X)),original17_sha=digest(stable(original)),y_sha=digest(y),weights_sha=digest(w),case_order=order,changed_rows=int(np.sum(~np.isclose(X[:,16],original[:,16],rtol=0,atol=0,equal_nan=True))));save(dest/'model_manifest.json',manifest);save(dest/'fit_verification.json',fits);save(dest/'training_designs.json',training);print('source clock fit',arm,name,len(rows),len(y),flush=True)
    save(dest/'model_manifest.json',manifest);choices={arm:{} for arm in ARMS}
    for m in meta:
        n=str(m['n']);name=profiles[n]['profile'];coords,X,Z=data[n];assert m['cluster'] not in manifest['original'][name]['train_clusters'];old16=clock_layers(bundles[name].previous.previous)[-1].original[0]['locator'].predict_proba(X)
        original_choice=oldchoices[n];assert original_choice['market_sha']==m['sha'];gate=original_choice['gate'];assert coords[gate['legacy_index']][:2]==coords[int(old16[:,1].argmax())][:2];choices['original'][n]=dict(source_sha=m['sha'],profile=name,bar=original_choice['selected'][0],direction=original_choice['selected'][1],gate=gate,scope='Completed original17 clock choice reused after exact15001 feature/model identity; no old refit/full replay.')
        for arm in ARMS:
            if arm=='original':continue
            prob=heads[arm][name].predict_proba(Z[arm]);g=choose(old16,prob,Z[arm][:,16]);choices[arm][n]=dict(source_sha=m['sha'],profile=name,bar=coords[g['index']][0],direction=coords[g['index']][1],gate=g,scope='Current-only price distance17; original16fallback/observed gate. Source2x2 hypothesis not PTgrade or eligibility.')
    for arm,records in choices.items():save(dest/arm/'sealed_market_choices.json',records)
    save(dest/'all_market_choices_sealed.json',dict(arms=list(ARMS),cases_per_arm=182,new_models=15,old_models_refitted=0,readout='current_only_same_distance_no_carry_no_episodeage'))
    cells=read(study/'full-visits-cells.json');ctl=read(out/'active_research_control.json');base=read(Path(ctl['predictions']));stats={}
    for arm in ARMS:
        summary={};changes=[]
        for scope in ('all','development','validation'):
            ms=[m for m in meta if scope=='all' or m['split']==scope];oldok=newok=gain=loss=changed=0
            for m in ms:
                n=str(m['n']);a=choices[arm][n];b=base[n];old=(b['bar'],b['direction']);new=(a['bar'],a['direction']);cs=[c for c in cells if c['n']==m['n']];x=all(old==(c['at'],c['side']) for c in cs);y=all(new==(c['at'],c['side']) for c in cs);oldok+=x;newok+=y;gain+=y and not x;loss+=x and not y;changed+=old!=new
                if scope=='all' and old!=new:changes.append(dict(n=m['n'],split=m['split'],old=old,new=new,old_all_clocks=x,new_all_clocks=y))
            summary[scope]=dict(cases=len(ms),old_clock=oldok,new_clock=newok,gain=gain,loss=loss,changed=changed)
        stats[arm]=summary;save(dest/arm/'clock_diagnostic.json',dict(stats=summary,changes=changes,full_automatic_required=arm!='original'))
    verify();save(dest/'clock_diagnostic_summary.json',stats);print('source clock diagnostics',stats,flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for n in ('study','source','out'):p.add_argument('--'+n,type=Path,required=True)
    run(**vars(p.parse_args()))
