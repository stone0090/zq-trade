"""Complete automatic source2x2: three new arms, original full control reused."""
import argparse
from copy import deepcopy
from pathlib import Path
import joblib
from .audit import read,save
from .contracts import Context,digest
from .facts import plain
from .parent_count_fit import sha
from .parent_count_outcome import flows
from .reaction_history_benchmark import DEST
from .reaction_history_source import ARMS
from .reaction_history_runtime import SourceClockFacts,install,predict
from .research_runtime_v14 import load
from .clock_cohort_coverage import clock_layers


def run(study,source,out):
    dest=out/DEST;spec=read(dest/'system_spec.json');spec_sha=digest(spec)
    def verify():
        for p,h in spec['frozen_sha256'].items():assert sha(p)==h,p
    verify();ctl=read(out/'active_research_control.json');assert ctl['scores']==[62,330,135];base=read(Path(ctl['predictions']));meta=read(study/'manifest.json');cells=read(study/'full-visits-cells.json');market=read(source/'读图行情.json');profiles=read(study/'learned-events.json');manifest=read(dest/'model_manifest.json');bundles={name:load(study,name) for name in manifest['original']};known=[('main14',Path(ctl['predictions']),base)];results={'original':base};scores={'original':flows(meta,cells,base,base)};identities={}
    save(dest/'original/automatic_predictions.json',base);save(dest/'original/automatic_score.json',dict(**scores['original'],execution=dict(new_full=0,reused_completed_main=182),scope='Unchanged completed main14outputs copied as factorial control, not replayed or newly executed.'))
    for arm in ARMS:
        if arm=='original':continue
        target=dest/arm;choices=read(target/'sealed_market_choices.json');heads={};changed={};cache=SourceClockFacts.from_files(out,arm)
        for name,ref in manifest[arm].items():
            assert sha(ref['path'])==ref['sha256'];saved=joblib.load(ref['path']);assert saved['spec_sha']==digest(read(dest/'fit_spec.json')) and saved['arm']==arm;head=saved['model'];heads[name]=head;bundle=bundles[name];updated=install(bundle,head);left=clock_layers(bundle.previous.previous);right=clock_layers(updated.previous.previous)
            for i in (0,2,3,4,5,6):
                for k,v in vars(left[i]).items():
                    if k!='previous':assert getattr(right[i],k) is v or getattr(right[i],k)==v
            assert right[1].clock_head is head and left[-1].original[0]['locator'] is right[-1].original[0]['locator'] and bundle.TY_model is updated.TY_model
            identities[arm+'/'+name]=dict(only_augmented_clock_head_and_source_fact_changed=True,raw16_fallback_identical=True,all_grading_models_parent_policies_identical=True,clock_probabilities_only_select_argmax=True)
        save(dest/'runtime_identity_controls.json',identities);pred={};sentinel=False
        with cache.scope():
            for m in meta:
                n=str(m['n']);name=profiles[n]['profile'];c=choices[n];path=target/'full_receipts'/f'{n}.json';assert digest(market[n])==m['sha']==c['source_sha'] and m['cluster'] not in manifest[arm][name]['train_clusters']
                if path.exists():
                    r=read(path);assert (r['spec_sha'],r['source_sha'],r['profile'])==(spec_sha,m['sha'],name);a=r['prediction'];pred[n]=a;sentinel|=bool(a['replayed'] and a.get('unchanged_sentinel'));continue
                same=next(((label,p,rows[n]) for label,p,rows in known if (rows[n]['bar'],rows[n]['direction'])==(c['bar'],c['direction'])),None);check=same is not None and not sentinel
                if same is not None and not check:
                    label,p,old=same;a=deepcopy(old);a.update(replayed=False,source_grading_sentinel=bool(a.get('unchanged_sentinel',False)),unchanged_sentinel=False,reused_from=label,research_variant='modular-reaction-history-'+arm);raw=None;origin=dict(path=str(p),sha256=sha(p),case=n)
                else:
                    raw=plain(predict(dict(dataset=market[n],sha256=m['sha']),bundles[name],heads[name],arm));assert (raw['bar'],raw['direction'])==(c['bar'],c['direction']);assert all(raw['clock_evidence_gate'][k]==v for k,v in c['gate'].items());a=dict(bar=raw['bar'],direction=raw['direction'],entry_sha=raw['entry_sha'],grades=raw['grades'],group=raw['research_horizon'],replayed=True,unchanged_sentinel=check,research_variant=raw['research_variant']);origin=None
                    if check:
                        assert all(a[k]==same[2][k] for k in ('bar','direction','entry_sha','grades','group'));sentinel=True
                    print('source actual full',arm,n,'sentinel' if check else 'changed',[base[n]['bar'],base[n]['direction']],'->',[a['bar'],a['direction']],a['grades'],a['group'],flush=True)
                assert digest(Context.freeze(market[n],a['bar'],a['direction']).dataset)==a['entry_sha'];save(path,dict(spec_sha=spec_sha,source_sha=m['sha'],n=m['n'],profile=name,prediction=a,raw_result=raw,grading_source=origin,sealed_clock_choice=c,scope='Automatic direction/clock. Same selected prefix plus all grading/parent/policies identity alone permits full-output reuse; an actual full samebranch sentinel perarm. No rating head or trade eligibility changed by source hypotheses.'));pred[n]=a
        assert len(pred)==182 and sentinel;save(target/'automatic_predictions.json',pred);sc=flows(meta,cells,base,pred);execution=dict(actual_full=sum(a['replayed'] for a in pred.values()),same_clock_full_reused=sum(not a['replayed'] for a in pred.values()),actual_same_clock_sentinel=sum(bool(a['replayed'] and a.get('unchanged_sentinel')) for a in pred.values()),clock_changed=sum((a['bar'],a['direction'])!=(base[n]['bar'],base[n]['direction']) for n,a in pred.items()),unscored_slots=491,all50_validation_exposed=True);sc['execution']=execution
        for m in meta:
            n=str(m['n']);r=read(target/'full_receipts'/f'{n}.json');a=pred[n];assert r['prediction']==a
            if a['replayed']:
                raw=r['raw_result'];assert raw is not None and (raw['bar'],raw['direction'],raw['entry_sha'],raw['grades'],raw['research_horizon'])==(a['bar'],a['direction'],a['entry_sha'],a['grades'],a['group'])
            else:
                assert r['raw_result'] is None and not a['unchanged_sentinel'];p=Path(r['grading_source']['path']);assert sha(p)==r['grading_source']['sha256'];prior=read(p)[n];assert all(a[k]==prior[k] for k in ('bar','direction','entry_sha','grades','group'))
        save(target/'automatic_score.json',sc);known.append((arm,target/'automatic_predictions.json',pred));results[arm]=pred;scores[arm]=sc;print('source automatic score',arm,sc['stats'],execution,'gain',dict(sc['whole_gains']),'loss',dict(sc['whole_losses']),flush=True)
    paired={}
    for old,new in [('original','recovered_history'),('original','small_test_peaks'),('recovered_history','recovered_and_small_tests'),('small_test_peaks','recovered_and_small_tests')]:paired[old+'__'+new]=flows(meta,cells,results[old],results[new])
    save(dest/'factorial_paired_outcomes.json',paired);summary={arm:{k:sc[k] for k in ('stats','dimensions','groups','whole_gains','whole_losses','group_gains','group_losses')} for arm,sc in scores.items()};save(dest/'automatic_summary.json',summary);verify();save(dest/'system_complete.json',dict(spec_sha=spec_sha,all_frozen_dependencies_exact=True,completed_original_main_reused=182,new_arm_full_cases=546,new_models=15,old_models_refitted=0,actual_full=sum(sc['execution']['actual_full'] for a,sc in scores.items() if a!='original'),complete_output_reused=sum(sc['execution']['same_clock_full_reused'] for a,sc in scores.items() if a!='original'),actual_same_clock_sentinels=3,all_receipt_provenance_audited=True,main_adopted=False));print('source2x2complete',{a:s['stats']['all'] for a,s in scores.items()},flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for n in ('study','source','out'):p.add_argument('--'+n,type=Path,required=True)
    run(**vars(p.parse_args()))
