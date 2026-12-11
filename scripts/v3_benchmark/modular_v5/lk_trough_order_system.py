"""Full acceptance after changed LK branches, with unchanged clock and C head."""
import argparse
from copy import deepcopy
from pathlib import Path
import joblib
from .audit import read,save
from .contracts import Context,digest
from .facts import plain
from .parent_count_fit import sha
from .parent_count_outcome import flows
from .parent_evidence_clock_cache import CachedClockFacts
from .research_runtime_v14 import load
from .lk_trough_order_collect import DEST
from .lk_trough_order_runtime import cached_measurements,point,predict


def run(study,source,out):
    dest=out/DEST;spec=read(dest/'system_spec.json');spec_sha=digest(spec)
    def verify():
        for p,h in spec['frozen_sha256'].items():assert sha(p)==h,p
    verify()
    ctl=read(out/'active_research_control.json');assert ctl['scores']==[62,330,135]
    base=read(Path(ctl['predictions']));points=read(Path(ctl['context_receipts']))['records']
    runtime=read(dest/'runtime_observations.json');cache=cached_measurements(points,runtime)
    choices=read(dest/'sealed_context_choices.json');manifest=read(dest/'model_manifest.json')
    meta=read(study/'manifest.json');by={m['n']:m for m in meta};market=read(source/'读图行情.json')
    cells=read(study/'full-visits-cells.json');profiles=read(study/'learned-events.json')
    bundles={name:load(study,name) for name in manifest};models={}
    for name,ref in manifest.items():
        assert sha(ref['path'])==ref['sha256'];saved=joblib.load(ref['path'])
        assert saved['spec_sha']==digest(read(dest/'fit_spec.json'))
        models[name]=saved['model']
    # One actual same-branch point sentinel must exercise an observed order fact.
    sentinel_key=next(k for k,c in choices.items() if c['same_LK'] and c['order_status']=='measured'
                      and points[k]['grades']['dl']=='S' and points[k]['grades']['lk'] in ('A','B'))
    reviews={};point_actual=point_reused=0
    for key,p in points.items():
        choice=choices[key];n=key.split('/')[0];name=profiles[n]['profile']
        assert by[int(n)]['cluster'] not in manifest[name]['train_clusters']
        path=dest/'point_receipts'/f"{key.replace('/','_')}.json"
        if path.exists():
            r=read(path);assert(r['spec_sha'],r['input_sha'])==(spec_sha,p['input_sha'])
        elif choice['same_LK'] and key!=sentinel_key:
            r=dict(spec_sha=spec_sha,input_sha=p['input_sha'],record=deepcopy(p),
                   actual=False,raw_features=None,
                   reused_from=dict(path=ctl['context_receipts'],sha256=sha(ctl['context_receipts']),key=key))
        else:
            record,f,receipts=point(market[n],p['at'],p['side'],bundles[name],models[name],cache)
            assert(record['input_sha'],record['parent'],record['rear'])==(p['input_sha'],p['parent'],p['rear'])
            assert record['grades']['dl']==p['grades']['dl'] and record['grades']['lk']==choice['new_LK']
            assert plain(record['lk_AB15_observation'])==p['lk_AB15_observation']
            assert record['lk_order_measurement']==runtime[key]
            assert receipts[0]['completed_fact_reused']
            assert f['LK_AB15_evidence']==choice['AB']
            for field in ('status','probability_C','confirmed_C','confidence_policy'):
                if field in choice['C']:assert f['LK_C_evidence'][field]==choice['C'][field]
            if choice['same_LK']:
                assert record['grades']==p['grades'] and record['pt_review']==p['pt_review']
            r=dict(spec_sha=spec_sha,input_sha=p['input_sha'],record=plain(record),actual=True,
                   raw_features=dict(AB=plain(f['LK_AB15_evidence']),C=plain(f['LK_C_evidence'])),reused_from=None)
            print('order actual point',key,p['grades']['lk'],'->',record['grades']['lk'],flush=True)
        save(path,r)
        record=deepcopy(r['record']);historical={k:record.pop(k) for k in
            ('lk_AB15_hook','lk_AB15_candidate','lk_candidate','initial_assembly','pre_pt') if k in record}
        record['previous_intermediate_receipt']=dict(fields=historical,source=r['reused_from'],
             scope='Historical compatibility hooks, not the current AB16 decision')
        record.update(lk_AB15_evidence=choice['AB'],lk_C_evidence=choice['C'],
            lk_order_measurement=runtime[key],lk_order_new_AB_hook=choice['new_AB_hook'],
            lk_order_input_roles=dict(AB_columns=16,C_columns=15,missing='Original15 fallback',
                                      source='Same current parent/window/head, one order scalar'),
            reused_from='recipe14_same_final_LK_branch' if not r['actual'] else None)
        assert record['grades']['lk']==choice['new_LK'];reviews[key]=record
        point_actual+=r['actual'];point_reused+=not r['actual']
    save(dest/'context_receipts.json',dict(records=reviews,
         scope='Given-clock diagnostic with actual current prerequisites, not automatic acceptance.'))
    clock_cache=CachedClockFacts.from_files(out);pred={};sentinel=False
    with clock_cache.scope():
        for m in meta:
            n=str(m['n']);prior=base[n];key=f"{n}/{prior['bar']}_{prior['direction']}"
            grades=reviews[key]['grades'];same=grades==prior['grades']
            check=same and not sentinel and choices[key]['order_status']=='measured'
            path=dest/'full_receipts'/f'{n}.json';name=profiles[n]['profile']
            if path.exists():
                receipt=read(path);assert(receipt['spec_sha'],receipt['source_sha'])==(spec_sha,m['sha'])
                a=receipt['prediction'];sentinel|=bool(a.get('unchanged_sentinel'))
            elif same and not check:
                a={**prior,'replayed':False,'unchanged_sentinel':False,
                   'research_variant':'modular-lk-trough-order-AB16-C15'}
                receipt=dict(spec_sha=spec_sha,source_sha=m['sha'],prediction=a,raw_result=None,
                   reused_from=dict(path=ctl['predictions'],sha256=sha(ctl['predictions']),case=n))
            else:
                raw=plain(predict(dict(dataset=market[n],sha256=m['sha']),bundles[name],models[name],cache))
                assert(raw['bar'],raw['direction'],raw['entry_sha'],raw['grades'])==(
                    prior['bar'],prior['direction'],prior['entry_sha'],grades)
                assert raw['lk_order_measurement']==runtime[key] and raw['lk_order_fact_reused']
                if check:assert raw['research_horizon']==prior['group'];sentinel=True
                a=dict(bar=raw['bar'],direction=raw['direction'],entry_sha=raw['entry_sha'],grades=grades,
                       group=raw['research_horizon'],replayed=True,unchanged_sentinel=check,
                       research_variant=raw['research_variant'])
                receipt=dict(spec_sha=spec_sha,source_sha=m['sha'],prediction=a,raw_result=raw,reused_from=None)
                print('order actual full',n,prior['grades']['lk'],'->',grades['lk'],a['group'],flush=True)
            assert digest(Context.freeze(market[n],a['bar'],a['direction']).dataset)==a['entry_sha']
            save(path,receipt);pred[n]=a
    assert len(pred)==182 and sentinel
    save(dest/'automatic_predictions.json',pred)
    score=flows(meta,cells,base,pred);save(dest/'automatic_score.json',score)
    given={};dimensions={}
    for scope in ('all','development','validation'):
        ms=[m for m in meta if scope=='all' or m['split']==scope];hits=[];exact=0
        for m in ms:
            local=[reviews[f"{c['n']}/{c['at']}_{c['side']}"]['grades'][c['dim']]==c['reference']
                   for c in cells if c['n']==m['n']]
            hits.extend(local);exact+=all(local)
        given[scope]=dict(cases=len(ms),cells=len(hits),exact=exact,flat=sum(hits))
    for dim in ('dl','pt','lk','sf','ty','dn'):
        refs=[c for c in cells if c['dim']==dim]
        dimensions[dim]=dict(total=len(refs),correct=sum(
            reviews[f"{c['n']}/{c['at']}_{c['side']}"]['grades'][dim]==c['reference'] for c in refs))
    save(dest/'given_context_score.json',dict(stats=given,dimensions=dimensions))
    for n,a in pred.items():
        r=read(dest/'full_receipts'/f'{n}.json');assert r['prediction']==a
        if not a['replayed']:
            origin=r['reused_from'];assert sha(origin['path'])==origin['sha256']
            source_pred=read(Path(origin['path']))[n]
            assert all(a[k]==source_pred[k] for k in ('bar','direction','entry_sha','grades','group'))
    verify()
    save(dest/'system_complete.json',dict(spec_sha=spec_sha,all_dependencies_exact=True,
         new_models=5,old_models_refitted=0,changed_context_branches=sum(not c['same_LK'] for c in choices.values()),
         point_actual=point_actual,point_reused=point_reused,point_same_branch_sentinel=sentinel_key,
         full_actual=sum(a['replayed'] for a in pred.values()),
         full_reused=sum(not a['replayed'] for a in pred.values()),actual_full_same_branch_sentinels=1,
         all_completed_new_facts_reused=True,old_clock_market_facts_replayed=0,
         full_cases=182,main_adopted=False,all50_validation_exposed=True,unscored_slots=491))
    print('order automatic',score['stats'],'whole gains',dict(score['whole_gains']),
          'losses',dict(score['whole_losses']),'given',given,flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    for arg in ('study','source','out'):parser.add_argument('--'+arg,type=Path,required=True)
    run(**vars(parser.parse_args()))
