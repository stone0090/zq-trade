"""Fixed-source LK partial15 joint letters versus the current split assembly."""
import argparse,hashlib
from collections import Counter,defaultdict
from pathlib import Path
from unittest.mock import patch
import joblib,numpy as np
from sklearn.base import clone
from .audit import read,save
from .contracts import Context,digest
from .facts import plain
from .clock_parent_span_benchmark import verify_sources
from .clock_cohort_coverage import clock_layers
from .research_runtime_v14 import load
from .lk_partial import FEATURES
from .lk_ab_partial_runtime import evaluate as evaluate_AB
from .lk_c_evidence import evaluate as evaluate_C
from .lk_joint_grade import evaluate
from .lk_joint_runtime import proposed_grade,point,predict
from .lk_ab_market_retention import score
from . import dl_same_band_bridge as bridge


def run(study,source,out):
    dest=out/'LK十五事实联合分级';spec=read(dest/'spec.json');verify_sources(spec)
    ctl=read(out/'active_research_control.json');assert ctl['scores']==[62,330,135]
    meta=read(study/'manifest.json');by={m['n']:m for m in meta};cells=read(study/'full-visits-cells.json');market=read(source/'读图行情.json');profiles=read(study/'learned-events.json')
    base=read(Path(ctl['predictions']));points=read(Path(ctl['context_receipts']))['records']
    designs=read(out/'LK独立C训练父窗对齐/training_designs.json');nested=read(out/'LK独立C训练父窗对齐/nested_selector_receipts.json');receipt_by={r['path']:r for r in nested}
    for r in nested:
        assert hashlib.sha256(Path(r['path']).read_bytes()).hexdigest()==r['sha256'];assert r['blocked'] not in r['train_clusters']
    bundles={name:load(study,name) for name in designs};models={};fits={};training={}
    for name,cohorts in designs.items():
        b11,b10,b9,b8,b7,b5,b4=clock_layers(bundles[name].previous.previous);old=b7.C_model;allowed=set(b4.original[0]['train_clusters']);rows=cohorts['all_market']
        for r in rows:
            assert by[r['n']]['split']=='development' and r['cluster'] in allowed
            receipt=receipt_by[r['selector_path']];assert receipt['outer']==name and receipt['blocked']==r['cluster'] and set(receipt['train_clusters'])==allowed-{r['cluster']}
            assert digest(Context.freeze(market[str(r['n'])],r['at'],r['side']).dataset)==r['input_sha']
            assert tuple(r['market_observation']['facts'])==FEATURES
            assert any(c['n']==r['n'] and c['dim']=='lk' and c['at']==r['at'] and c['side']==r['side'] and c['reference']==r['reference_lk'] for c in cells)
        X=np.asarray([list(r['market_observation']['facts'].values()) for r in rows]);binary=[r['target_C'] for r in rows];letters=[r['reference_lk'] for r in rows]
        replica=clone(old).fit(X,binary)
        for f in ('mean_','var_','scale_'):np.testing.assert_array_equal(getattr(old[0],f),getattr(replica[0],f))
        for a,b in zip(old[-1].estimators_,replica[-1].estimators_):
            np.testing.assert_array_equal(a.tree_.__getstate__()['nodes'],b.tree_.__getstate__()['nodes']);np.testing.assert_array_equal(a.tree_.value,b.tree_.value)
        np.testing.assert_array_equal(old.predict_proba(X),replica.predict_proba(X))
        path=dest/f'{name}.joblib'
        if path.exists():saved=joblib.load(path);assert saved['spec_sha']==digest(spec);model=saved['model']
        else:
            model=clone(old).fit(X,letters);joblib.dump(dict(model=model,spec_sha=digest(spec),features=list(FEATURES),target='LK_joint_letters',train_clusters=sorted(allowed)),path)
        for a,b in zip(model,old):assert a.get_params()==b.get_params()
        for f in ('mean_','var_','scale_'):np.testing.assert_array_equal(getattr(old[0],f),getattr(model[0],f))
        models[name]=model;fits[name]=dict(rows=len(rows),classes=Counter(letters),observed_model_classes=model.classes_.tolist(),binary_C_128_trees_scaler_and_probabilities_exact=True,unchanged_scaler=True,train_clusters=sorted(allowed),X_sha=digest(X.tolist()),binary_targets_sha=digest(binary),letter_targets_sha=digest(letters));training[name]=dict(case_order=[r['n'] for r in rows],input_rows=[dict(n=r['n'],at=r['at'],side=r['side'],input_sha=r['input_sha'],cluster=r['cluster'],selector_path=r['selector_path']) for r in rows]);print('fit joint',name,len(rows),Counter(letters),flush=True)
    save(dest/'fit_verification.json',fits);save(dest/'training_identity.json',training)
    choices={};checks=Counter()
    for key,p in points.items():
        n=key.split('/')[0];name=profiles[n]['profile'];_,_,_,b8,b7,*_=clock_layers(bundles[name].previous.previous)
        assert by[int(n)]['cluster'] not in fits[name]['train_clusters'];obs=p['lk_AB15_observation'];AB=evaluate_AB(obs,b8.AB_model,'partial15');C=evaluate_C(obs,b7.C_model)
        old=proposed_grade(p['raw_heads']['lk'],AB,C,evaluate(obs,None));old='不适用' if p['grades']['dl']!='S' else old
        assert old==p['grades']['lk'],key;checks['disabled_split_final_LK_exact']+=1
        proposal=evaluate(obs,models[name]);candidate=proposed_grade(p['raw_heads']['lk'],AB,C,proposal);candidate='不适用' if p['grades']['dl']!='S' else candidate
        choices[key]=plain(dict(input_sha=p['input_sha'],old_split_LK=old,new_LK=candidate,same_LK=candidate==old,proposal=proposal,AB=AB,C=C))
        checks['qualified_joint_proposals']+=proposal['grade'] is not None
        checks['changed_effective_LK']+=candidate!=old
    save(dest/'sealed_choices.json',choices);save(dest/'split_controls.json',checks);print('choices',dict(checks),flush=True)
    disabled=[]
    for n in (52,54,136):
        a=base[str(n)];name=profiles[str(n)]['profile'];old=points[f"{n}/{a['bar']}_{a['direction']}"];r,f=point(market[str(n)],a['bar'],a['direction'],bundles[name],None)
        assert (r['input_sha'],r['parent'],r['rear'],r['grades'],r['pt_review'])==(old['input_sha'],old['parent'],old['rear'],old['grades'],old['pt_review'])
        assert plain(r['lk_AB15_observation'])==old['lk_AB15_observation'];disabled.append(dict(n=n,point=True,all_grades_and_PT_trace_exact=True))
    n='52';m=by[int(n)];a=predict(dict(dataset=market[n],sha256=m['sha']),bundles[profiles[n]['profile']],None)
    assert (a['bar'],a['direction'],a['entry_sha'],a['grades'],a['research_horizon'])==(base[n]['bar'],base[n]['direction'],base[n]['entry_sha'],base[n]['grades'],base[n]['group'])
    save(dest/'disabled_actual_controls.json',dict(points=disabled,full_case=52,full_all_grades_and_horizon_exact=True))
    path=dest/'partial_contexts.json';reviews=read(path) if path.exists() else {}
    for key,p in points.items():
        if key in reviews:continue
        choice=choices[key];name=profiles[key.split('/')[0]]['profile']
        if choice['same_LK']:r={**p,'reused_from':'recipe14_same_effective_LK'}
        else:
            captured=[];old_bridge=bridge.produce
            def capture(ctx,selector):
                result=old_bridge(ctx,selector);captured.append(dict(context_key=result.context_key,status=result.status,facts=result.facts,spans=result.spans));return result
            with patch.object(bridge,'produce',capture):r,f=point(market[key.split('/')[0]],p['at'],p['side'],bundles[name],models[name])
            assert (r['input_sha'],r['parent'],r['rear'])==(p['input_sha'],p['parent'],p['rear']);assert r['grades']['dl']==p['grades']['dl'] and r['grades']['lk']==choice['new_LK']
            assert plain(r['lk_AB15_observation'])==p['lk_AB15_observation'];assert r['lk_joint15_evidence']==choice['proposal'];assert len(captured)==1
            r['DL_bridge_qualification']=captured[0]
            for field in ('PT_object_v9','measurement_roles'):
                if field in p:r[field]=p[field] # Same market parent/object; LK-only change.
            r['reused_from']=None;print('point joint',key,p['grades']['lk'],'->',r['grades']['lk'],flush=True)
        r['lk_joint15_evidence']=choice['proposal'];r['lk_evidence_roles']='Qualified joint proposal or exact original split fallback; actual downstream gates retained.'
        reviews[key]=plain(r);save(path,reviews)
    save(dest/'context_receipts.json',dict(records=reviews,scope='Same market clock/parent, actual LK proposal inserted before prerequisite gates; supplied-clock diagnostic only.'))
    path=dest/'partial_predictions.json';pred=read(path) if path.exists() else {};sentinel=any(r.get('unchanged_sentinel') for r in pred.values())
    for m in meta:
        n=str(m['n'])
        if n in pred:continue
        old=base[n];key=f"{n}/{old['bar']}_{old['direction']}";same=choices[key]['same_LK'];check=same and not sentinel;grades=reviews[key]['grades']
        if same and not check:a={**old,'replayed':False,'reused_from':'recipe14_same_LK'}
        else:
            actual=predict(dict(dataset=market[n],sha256=m['sha']),bundles[profiles[n]['profile']],models[profiles[n]['profile']])
            assert (actual['bar'],actual['direction'],actual['entry_sha'],actual['grades'])==(old['bar'],old['direction'],old['entry_sha'],grades)
            if check:assert actual['research_horizon']==old['group'];sentinel=True
            a=dict(bar=actual['bar'],direction=actual['direction'],entry_sha=actual['entry_sha'],grades=grades,group=actual['research_horizon'],replayed=True,unchanged_sentinel=check);print('full joint',n,flush=True)
        pred[n]=a;save(path,pred)
    save(dest/'automatic_predictions.json',pred);scores=score(meta,cells,base,pred);save(dest/'automatic_score.json',scores)
    given=defaultdict(Counter);independent=defaultdict(Counter);raw_rows=[]
    for m in meta:
        hits=[reviews[f"{c['n']}/{c['at']}_{c['side']}"]['grades'][c['dim']]==c['reference'] for c in cells if c['n']==m['n']]
        for scope in ('all',m['split']):given[scope].update(cases=1,cells=len(hits),exact=all(hits),flat=sum(hits))
    for c in cells:
        if c['dim']!='lk':continue
        key=f"{c['n']}/{c['at']}_{c['side']}";p=choices[key]['proposal'];supported=c['reference'] in p.get('classes',[]);qualified=p['grade'] is not None;hit=p['grade']==c['reference']
        for scope in ('all',by[c['n']]['split']):independent[scope].update(total=1,observed=p['status']=='measured',qualified=qualified,correct=hit,unsupported_reference_class=not supported)
        raw_rows.append(dict(n=c['n'],reference=c['reference'],proposal=p,supported_reference_class=supported))
    save(dest/'given_context_score.json',dict(stats=given));save(dest/'independent_LK128_score.json',dict(stats=independent,rows=raw_rows,scope='Standalone joint letters at supplied reference clocks; unqualified counted as not correct, conditional precision also available from correct/qualified. Not automatic or blind validation.'))
    verify_sources(spec);print('joint score',scores['stats'],flush=True);print('independent LK',dict(independent),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for name in ('study','source','out'):p.add_argument('--'+name,type=Path,required=True)
    run(**vars(p.parse_args()))
