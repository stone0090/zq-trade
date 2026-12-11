"""Append missing coherent development positives; cross16/17 frozen model roles."""
import argparse
from pathlib import Path
from collections import Counter,defaultdict
import joblib
import numpy as np
from sklearn.base import clone
from .audit import read,save
from .contracts import digest,score_case
from .clock_cohort_coverage import eligible_additions,clock_layers,install_clocks
from .clock_measured_gate import choose
from .clock_reaction_price_tie import FEATURE
from .research_runtime_v12 import load,predict,VERSION
from .clock_parent_span_benchmark import verify_sources
from .lk_ab_market_retention import score


def durable(X):return [[float(v) if np.isfinite(v) else None for v in row] for row in X]


def exact_forest(old,replica,X):
    assert len(old._predictors)==len(replica._predictors)==65
    for a,b in zip(old._predictors,replica._predictors):
        assert len(a)==len(b)
        for x,y in zip(a,b):np.testing.assert_array_equal(x.nodes,y.nodes)
    np.testing.assert_array_equal(old.predict_proba(X),replica.predict_proba(X))


def run(study,source,out):
    dest=out/'入口遗漏开发监督覆盖2x2';spec=read(dest/'spec.json');verify_sources(spec);ctl=read(out/'active_research_control.json');assert ctl['variant']==VERSION and ctl['scores']==[59,325,135]
    meta=read(study/'manifest.json');by={m['n']:m for m in meta};cells=read(study/'full-visits-cells.json');profiles=read(study/'learned-events.json');market=read(source/'读图行情.json');base=read(Path(ctl['predictions']));old_design=read(out/'入口连续外收单特征/training_designs.json');verified=read(out/'入口几何反应价距离_单位化并列/training_designs.json');data={};coords_by_n={}
    for m in meta:
        n=m['n'];raw=read(out/'入口启动前原父窗长度/market_facts'/f'{n:03}.json');aug=read(out/'入口几何反应价距离_单位化并列/market_facts'/f'{n:03}.json');assert raw['market_sha']==aug['market_sha']==m['sha'] and raw['coords']==aug['coords'];assert digest(market[str(n)])==m['sha'];X=np.asarray(raw['original16']);Z=np.column_stack((X,[np.nan if o['facts']['value'] is None else o['facts']['value'] for o in aug['observations']]));data[n]=(raw['coords'],X,Z);coords_by_n[n]=raw['coords']
    bundles={name:load(study,name) for name in old_design};heads={};fits={};designs={}
    for name,rows in old_design.items():
        b=bundles[name];_,b10,*_,b4=clock_layers(b);old16=b4.original[0]['locator'];old17=b10.clock_head;allowed=set(b4.original[0]['train_clusters']);added,excluded=eligible_additions(meta,cells,rows,coords_by_n,allowed);oldX=[];oldZ=[];oldy=[];oldw=[]
        for r in rows:
            n=r['n'];assert by[n]['split']=='development' and by[n]['cluster']==r['source'] and r['source'] in allowed and r['input_sha']==by[n]['sha'];coords,X,Z=data[n];assert coords==r['coords'];oldX.extend(X);oldZ.extend(Z);oldy.extend(r['targets']);oldw.extend(r['weights'])
        oldX=np.asarray(oldX);oldZ=np.asarray(oldZ);prior=verified[name];assert prior['original_training_order']==[r['n'] for r in rows];assert (prior['old16_sha'],prior['new17_sha'],prior['targets_sha'],prior['sample_weights_sha'])==(digest(oldX.tolist()),digest(durable(oldZ)),digest(oldy),digest(oldw))
        # Controls prove the exact former650 trees, without replacing any old file.
        exact_forest(old16,clone(old16).fit(oldX,oldy,sample_weight=oldw),oldX);exact_forest(old17,clone(old17).fit(oldZ,oldy,sample_weight=oldw),oldZ)
        X=list(oldX);Z=list(oldZ);y=list(oldy);weights=list(oldw)
        for r in added:
            coords,a,z=data[r['n']];assert r['source'] in allowed and by[r['n']]['split']=='development';X.extend(a);Z.extend(z);y.extend(r['targets']);weights.extend(r['weights'])
        X=np.asarray(X);Z=np.asarray(Z);np.testing.assert_array_equal(X[:len(oldX)],oldX);np.testing.assert_array_equal(Z[:len(oldZ)],oldZ);assert y[:len(oldy)]==oldy and weights[:len(oldw)]==oldw
        heads[name]={}
        for columns,original,matrix in [(16,old16,X),(17,old17,Z)]:
            model_path=dest/f'{name}_{columns}.joblib'
            if model_path.exists():saved=joblib.load(model_path);assert saved['spec_sha']==digest(spec);head=saved['model']
            else:
                head=clone(original).fit(matrix,y,sample_weight=weights);joblib.dump(dict(model=head,columns=columns,train_clusters=sorted(allowed),spec_sha=digest(spec),extra_feature=FEATURE if columns==17 else None,missing='native_nan' if columns==17 else None,training_cohort='original_cases_then_missing_coherent_development_positives'),model_path)
            assert head.get_params()==original.get_params();np.testing.assert_array_equal(head.classes_,original.classes_);heads[name][columns]=head
        designs[name]=dict(old_rows=len(rows),old_training_order=[r['n'] for r in rows],old16_sha=digest(oldX.tolist()),old17_sha=digest(durable(oldZ)),old_targets_sha=digest(oldy),old_weights_sha=digest(oldw),appended_rows=added,excluded=excluded,expanded_training_order=[r['n'] for r in rows+added],new16_sha=digest(X.tolist()),new17_sha=digest(durable(Z)),new_targets_sha=digest(y),new_weights_sha=digest(weights));fits[name]=dict(old_cases=len(rows),new_cases=len(rows)+len(added),added_cases=[r['n'] for r in added],candidate_rows=len(y),added_candidate_rows=len(y)-len(oldy),train_clusters=sorted(allowed),old130_trees_exact=True,parameters_unchanged=True,positive_facts_added=sum(bool(t and np.isfinite(data[r['n']][2][i,-1])) for r in added for i,t in enumerate(r['targets'])));print('fit',name,fits[name],flush=True)
    save(dest/'training_designs.json',designs);save(dest/'fit_verification.json',fits)
    # Seal all four market-only choices before any reference scoring or grade execution.
    all_clocks={arm:{} for arm in ['original16_original17','expanded16_original17','original16_expanded17','expanded16_expanded17']};altered={arm:{} for arm in all_clocks}
    for arm in all_clocks:
        use16=arm.startswith('expanded16');use17=arm.endswith('expanded17')
        for name,b in bundles.items():altered[arm][name]=install_clocks(b,heads[name][16] if use16 else None,heads[name][17] if use17 else None)
        for m in meta:
            n=m['n'];name=profiles[str(n)]['profile'];b=altered[arm][name];_,b10,*_,b4=clock_layers(b);assert m['cluster'] not in b4.original[0]['train_clusters'];coords,X,Z=data[n];g=choose(b4.original[0]['locator'].predict_proba(X),b10.clock_head.predict_proba(Z),Z[:,-1]);clock=coords[g['index']][:2];all_clocks[arm][str(n)]={**g,'legacy_clock':coords[g['legacy_index']][:2],'proposed_clock':coords[g['proposed_index']][:2],'selected_clock':clock}
            if arm=='original16_original17':assert clock==[base[str(n)]['bar'],base[str(n)]['direction']]
        save(dest/arm/'market_clocks.json',all_clocks[arm])
    save(dest/'all_clocks_sealed.json',dict(arms=4,cases=182,scope='No given parent/entry/direction supplied to model selection; reference clocks used only by development-cohort supervision. All clock choices frozen before grading.'))
    # Learned-clock mirror stress reuses the eight completed mirror matrices.
    fixtures=read(out/'入口显式候选方向/geometry_mirror_stress.json')['rows'];stress={}
    for arm in all_clocks:
        records=[]
        for old in fixtures:
            n=old['n'];name=profiles[str(n)]['profile'];b=altered[arm][name];_,b10,*_,b4=clock_layers(b);r=read(out/'入口几何反应价距离_单位化并列'/f'mirror_matrix_{n:03}.json');X=np.asarray(r['original16']);extra=np.asarray([np.nan if v is None else v for v in r['extra']]);Z=np.column_stack((X,extra));g=choose(b4.original[0]['locator'].predict_proba(X),b10.clock_head.predict_proba(Z),extra);clock=r['coords'][g['index']][:2];original=all_clocks[arm][str(n)]['selected_clock'];expected=[original[0],'short' if original[1]=='long' else 'long'];records.append(dict(n=n,original_clock=original,mirrored_clock=clock,expected=expected,passed=clock==expected))
        stress[arm]=dict(rows=records,passed=sum(r['passed'] for r in records),total=len(records))
    save(dest/'learned_clock_mirror_stress.json',stress);print('mirror',{k:v['passed'] for k,v in stress.items()},flush=True)
    known=[('primary_recipe12',base)];summary={}
    for arm in ['expanded16_original17','original16_expanded17','expanded16_expanded17']:
        folder=dest/arm;path=folder/'partial_automatic_predictions.json';pred=read(path) if path.exists() else {};sentinel=any(r.get('unchanged_sentinel') for r in pred.values())
        for m in meta:
            n=str(m['n'])
            if n in pred:continue
            clock=all_clocks[arm][n]['selected_clock'];same=next(((key,p[n]) for key,p in known if [p[n]['bar'],p[n]['direction']]==clock),None);check=same is not None and not sentinel
            if same and not check:a={**same[1],'replayed':False,'reused_from':same[0]}
            else:
                actual=predict(dict(dataset=market[n],sha256=m['sha']),altered[arm][profiles[n]['profile']]);assert [actual['bar'],actual['direction']]==clock;assert actual['clock_evidence_gate']==all_clocks[arm][n]
                if check:assert (actual['grades'],actual['research_horizon'],actual['entry_sha'])==(same[1]['grades'],same[1]['group'],same[1]['entry_sha']);sentinel=True
                a=dict(bar=actual['bar'],direction=actual['direction'],entry_sha=actual['entry_sha'],grades=actual['grades'],group=actual['research_horizon'],pt_review=actual['pt_review'],DL_band_bridge=actual['DL_band_bridge'],replayed=True,unchanged_sentinel=check);print('full',arm,n,[base[n]['bar'],base[n]['direction']],'->',clock,flush=True)
            pred[n]=a;save(path,pred)
        assert sentinel;save(folder/'automatic_predictions.json',pred);scores=score(meta,cells,base,pred);changes=[];clockscore=defaultdict(Counter);shorts=[]
        for m in meta:
            n=str(m['n']);p=pred[n];old=base[n];cs=[c for c in cells if c['n']==m['n']];a=score_case(old,cs);z=score_case(p,cs);oldclock=[old['bar'],old['direction']];newclock=[p['bar'],p['direction']];oldok=all(oldclock==[c['at'],c['side']] for c in cs);newok=all(newclock==[c['at'],c['side']] for c in cs)
            for scope in ['all',m['split']]:clockscore[scope].update(cases=1,old_all_clocks=oldok,new_all_clocks=newok,changed=oldclock!=newclock,gain=newok and not oldok,loss=oldok and not newok)
            if oldclock!=newclock or p['grades']!=old['grades'] or p['group']!=old['group']:changes.append(dict(n=m['n'],split=m['split'],cluster=m['cluster'],old=old,new=p,old_exact=a['exact'],new_exact=z['exact'],old_hits=a['hits'],new_hits=z['hits']))
            if any(c['side']=='short' for c in cs):shorts.append(dict(n=m['n'],reference_clocks=sorted(set((c['at'],c['side']) for c in cs)),old_clock=oldclock,new_clock=newclock,old_hits=a['hits'],new_hits=z['hits']))
        scores['changes']=changes;save(folder/'automatic_score.json',scores);save(folder/'clock_score.json',dict(stats=clockscore));save(folder/'short_reference_score.json',shorts);save(folder/'given_context_score.json',dict(reused_from=ctl['given_context_score'],scope='All rating heads, context, count/guard/price-bridge policies unchanged at fixed inputs. Diagnostic only; clocks alone vary, so no diagnostic replay.'));summary[arm]=dict(scores=scores['stats'],clock=clockscore);known.append((arm,pred));print('score',arm,scores['stats'],flush=True);print('clock',arm,dict(clockscore),flush=True)
    save(dest/'summary.json',dict(arms=summary,completed_control=[59,325,135],scope='Missing development positives added only; all former rows/order/labels/weights and cached16/17 facts fixed. No validation labels fit, all other recipe12 policies retained.'));verify_sources(spec)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for n in ['study','source','out']:p.add_argument(n,type=Path)
    run(**vars(p.parse_args()))
