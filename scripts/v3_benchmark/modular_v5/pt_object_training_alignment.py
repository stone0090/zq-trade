"""Same-cohort PT61 training-cutoff alignment; reuse the completed inference arm."""
import argparse
import hashlib
from pathlib import Path
from contextlib import contextmanager
from unittest.mock import patch
from dataclasses import replace
from collections import Counter
import joblib
import numpy as np
from sklearn.base import clone
from .audit import read,save
from .contracts import Context,digest
from .facts import plain
from .pt_grade import KEEP,PTPriorHead
from . import pt_object_scope as objects,pt_object_scope_runtime as policy
from .research_runtime_v8 import load
from .research_runtime_v3 import context_scope
from .clock_parent_span_benchmark import verify_sources
from .lk_ab_market_retention import score
from v3_entry_events import measure_entry
from v5_release_eligibility import facts
from v5_bound_excursion_replay import prepare as legacy_prepare
from v5_excursion_band_rank import options as legacy_options


@contextmanager
def legacy_training_pool():
    with patch.object(objects,'prepare_expanded',legacy_prepare),patch.object(objects,'extend_options',legacy_options):yield


def with_grader(bundle,model):
    b7=bundle.previous;b5=b7.previous;b4=b5.previous
    return replace(bundle,previous=replace(b7,previous=replace(b5,previous=replace(b4,pt={**b4.pt,'grader':PTPriorHead(model)}))))


def run(study,source,out):
    dest=out/'PT启动前训练输入对齐2x2';spec=read(dest/'spec.json');verification=spec
    if (dest/'corrected_execution.json').exists():
        execution=read(dest/'corrected_execution.json');assert execution['design_spec_sha']==digest(spec)
        source_path=str(Path(__file__).resolve());assert hashlib.sha256(Path(source_path).read_bytes()).hexdigest()==execution['current_source_sha']
        frozen=dict(spec['frozen_sha256']);prior=frozen.pop(source_path);assert prior==execution['original_source_sha'];frozen[execution['original_source_archive']]=prior;verification={**spec,'frozen_sha256':frozen}
    verify_sources(verification);ctl=read(out/'active_research_control.json');assert ctl['scores']==[55,316,133]
    meta=read(study/'manifest.json');by={m['n']:m for m in meta};market=read(source/'读图行情.json');profiles=read(study/'learned-events.json');original=read(out/'PT评级去直接启动特征/training_designs.json');geometry=read(out/'PT训练输入生产者2x2/training_designs.json');nested=read(out/'PT训练输入生产者2x2/nested_selector_receipts.json');receipts={(r['outer'],r['blocked']):r for r in nested};rankers={};bundles={name:load(study,name) for name in original};designs={};checks=Counter()
    for r in nested:
        assert hashlib.sha256(Path(r['path']).read_bytes()).hexdigest()==r['sha256'];assert r['blocked'] not in r['train_clusters'];checks['nested_selectors_reused']+=1
    if (dest/'training_designs.json').exists():designs=read(dest/'training_designs.json')
    # All historical matrices must reproduce before any new model is fitted.
    for name,rows in original.items():
        b4=bundles[name].previous.previous.previous;allowed=set(b4.pt['train_sources']);oldgeo=geometry[name]['legacy_legacy'];assert len(rows)==len(oldgeo)
        if name in designs:
            assert len(designs[name])==len(rows)
            for row,g,cached in zip(rows,oldgeo,designs[name]):
                n=row['n'];assert (cached['n'],cached['key'],cached['y'],cached['input_sha'],cached['parent'])==(n,row['key'],row['y'],g['input_sha'],g['spans']['parent_hypothesis'])
                assert by[n]['split']=='development' and by[n]['cluster'] in allowed
                assert cached['selector_path']==receipts[name,by[n]['cluster']]['path'];assert set(receipts[name,by[n]['cluster']]['train_clusters'])==allowed-{by[n]['cluster']}
                np.testing.assert_allclose(cached['old66'],row['vector'],rtol=1e-12,atol=1e-12);np.testing.assert_array_equal(cached['new66'][45:],cached['old66'][45:]);checks['original_training66_vectors_reproduced']+=1
            print('reused matrix',name,len(rows),flush=True);continue
        designs[name]=[]
        for row,g in zip(rows,oldgeo):
            n=row['n'];assert (n,row['key'],row['y'])==(g['n'],g['key'],g['y']);assert by[n]['split']=='development' and by[n]['cluster'] in allowed;blocked=by[n]['cluster'];receipt=receipts[name,blocked];assert set(receipt['train_clusters'])==allowed-{blocked}
            cache_key=name,blocked
            if cache_key not in rankers:
                saved=joblib.load(receipt['path']);assert saved['identity']==receipt['identity'];rankers[cache_key]=saved['model']
            rank=rankers[cache_key];at,side=row['key'].split('_');ctx=Context.freeze(market[str(n)],int(at),side);assert digest(ctx.dataset)==g['input_sha'];parent=g['spans']['parent_hypothesis'];launch=len(ctx.dataset['bars'])-int(measure_entry(ctx.dataset['bars'],side)['proposal_bars'])
            with legacy_training_pool():
                old=objects.measure(ctx,parent,launch,rank,'assessment_legacy').result
                new=objects.measure(ctx,parent,launch,rank,'before_launch').result
            assert old.status==new.status=='measured','Fixed cohort cannot silently lose an input'
            extra=facts(ctx.dataset['bars'],side);x=old.facts['vector45']+extra;z=new.facts['vector45']+extra;np.testing.assert_allclose(x,row['vector'],rtol=1e-12,atol=1e-12);np.testing.assert_allclose(x,g['vector'],rtol=1e-12,atol=1e-12);np.testing.assert_array_equal(z[45:],x[45:])
            designs[name].append(dict(n=n,key=row['key'],y=row['y'],input_sha=g['input_sha'],cluster=blocked,selector_path=receipt['path'],old66=x,new66=z,old_object=old.facts,new_object=new.facts,parent=parent));checks['original_training66_vectors_reproduced']+=1
        print('matrix',name,len(rows),flush=True);save(dest/'partial_training_designs.json',designs)
    save(dest/'training_designs.json',designs);fitted={};fitstats={}
    for name,rows in designs.items():
        old=bundles[name].previous.previous.previous.pt['grader'].model;X=np.asarray([r['new66'] for r in rows])[:,KEEP];y=[r['y'] for r in rows];path=dest/f'{name}.joblib'
        if path.exists():
            saved=joblib.load(path);assert saved['spec_sha']==digest(spec);head=saved['model']
        else:
            head=clone(old).fit(X,y);joblib.dump(dict(model=head,features=list(KEEP),train_sources=sorted(bundles[name].previous.previous.previous.pt['train_sources']),spec_sha=digest(spec),input_cutoff='before_launch'),path)
        assert {k:v for k,v in head.get_params(deep=False).items() if k!='steps'}=={k:v for k,v in old.get_params(deep=False).items() if k!='steps'}
        for (name_a,a),(name_b,b) in zip(head.steps,old.steps):assert name_a==name_b and a.get_params()==b.get_params()
        fitted[name]=with_grader(bundles[name],head);fitstats[name]=dict(cases=len(rows),classes=Counter(y),changed_vectors=sum(r['old66']!=r['new66'] for r in rows),columns=61,parameters_unchanged=True);print('fit',name,fitstats[name],flush=True)
    save(dest/'fit_verification.json',fitstats);points=read(Path(ctl['context_receipts']))['records'];base=read(Path(ctl['predictions']));prior=out/'PT对象完整启动前截止';oldobjects={m:read(prior/m/'context_reviews.json') for m in ['assessment_legacy','before_launch']};known=[('primary_recipe8',base),('old_train_before_launch',read(prior/'before_launch/automatic_predictions.json'))];cache={};original_producer=policy.produce
    def cached_producer(context,selector,mode):
        key=context.key,id(selector),mode
        if key not in cache:cache[key]=original_producer(context,selector,mode)
        return cache[key]
    cells=read(study/'full-visits-cells.json');summary={}
    with patch.object(policy,'produce',cached_producer):
        for mode in ['assessment_legacy','before_launch']:
            folder=dest/('new_train_'+mode);path=folder/'partial_context_reviews.json';reviews=read(path) if path.exists() else {}
            for key,p in points.items():
                if key in reviews:continue
                n=int(key.split('/')[0]);b4=fitted[profiles[str(n)]['profile']].previous.previous.previous;assert by[n]['cluster'] not in b4.pt['train_sources']
                if p['side']=='short':r=dict(grades=p['grades'],trace=p['pt_review'],reused=True)
                else:
                    with context_scope(b4):g,t=policy.review(market[str(n)],p['at'],p['side'],p['pre_pt'],b4.pt,b4.stop,mode,True,'candidate',0)
                    r=plain(dict(grades=g,trace=t,reused=False));obj=r['trace'].get('PT_object');oldobj=oldobjects[mode][key]['trace'].get('PT_object');assert obj==oldobj,'Inference object must not depend on the new grade head'
                reviews[key]=r;save(path,reviews)
            save(folder/'context_reviews.json',reviews);path=folder/'partial_automatic_predictions.json';pred=read(path) if path.exists() else {};sentinel=any(p.get('unchanged_sentinel') for p in pred.values())
            for m in meta:
                key=str(m['n'])
                if key in pred:continue
                b=base[key];k=f"{key}/{b['bar']}_{b['direction']}";grades=reviews[k]['grades'];same=next(((name,p[key]) for name,p in known if p[key]['grades']==grades),None);check=same is not None and b['direction']=='long' and not sentinel
                if same and not check:r={**same[1],'replayed':False,'reused_from':same[0]}
                else:
                    result=policy.predict(dict(dataset=market[key],sha256=m['sha']),fitted[profiles[key]['profile']],mode);assert (result['bar'],result['direction'],result['entry_sha'],result['grades'])==(b['bar'],b['direction'],b['entry_sha'],grades)
                    if check:assert result['research_horizon']==same[1]['group'];sentinel=True
                    r=dict(bar=result['bar'],direction=result['direction'],grades=grades,group=result['research_horizon'],entry_sha=result['entry_sha'],replayed=True,unchanged_sentinel=check,pt_review=result['pt_review']);print('full',mode,m['n'],flush=True)
                pred[key]=r;save(path,pred)
            save(folder/'automatic_predictions.json',pred);scores=score(meta,cells,base,pred);assert [scores['stats']['all'][k] for k in ['old_exact','old_flat','old_group']]==ctl['scores'];save(folder/'automatic_score.json',scores);summary[mode]=scores['stats'];known.append(('new_train_'+mode,pred));print('score',mode,scores['stats'],flush=True)
    checks['inference_object_cache_entries']=len(cache);save(dest/'checks.json',checks);save(dest/'summary.json',dict(new_training_arms=summary,existing_controls=dict(old_train_old_infer=[55,316,133],old_train_prelaunch_infer=[55,315,133]),scope='One fixed training-cutoff factor at each inference cutoff; original candidate pool/parent training geometry and all model parameters retained. No validation labels fit.'));verify_sources(verification)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('study','source','out'):p.add_argument(arg,type=Path)
    run(**vars(p.parse_args()))
