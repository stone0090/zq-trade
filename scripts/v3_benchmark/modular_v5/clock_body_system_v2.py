"""Actual automatic182/601/182 acceptance of one added clock body fact."""
import argparse
from pathlib import Path
from copy import deepcopy
import joblib
from .audit import read,save
from .contracts import Context,digest
from .facts import plain
from .parent_count_fit import sha
from .parent_count_outcome import flows
from .clock_evidence_alignment_audit import DEST
from .clock_body_runtime_v2 import BoundBodyHead,install,predict,VERSION
from .research_runtime_v14 import load
from .clock_cohort_coverage import clock_layers
from .parent_evidence_clock_cache import CachedClockFacts


def run(study,source,out):
    dest=out/DEST;spec=read(dest/'system_spec_public17.json');spec_sha=digest(spec)
    def verify():
        for p,h in spec['frozen_sha256'].items():assert sha(p)==h,p
    verify();ctl=read(out/'active_research_control.json');assert ctl['scores']==[62,330,135];base=read(Path(ctl['predictions']));meta=read(study/'manifest.json');cells=read(study/'full-visits-cells.json');market=read(source/'读图行情.json');profiles=read(study/'learned-events.json');manifest=read(dest/'model_manifest.json');choices=read(dest/'sealed_market_choices.json');bundles={n:load(study,n) for n in manifest};heads={};cache=CachedClockFacts.from_files(out);identities={}
    for name,ref in manifest.items():
        assert sha(ref['path'])==ref['sha256'];saved=joblib.load(ref['path']);assert saved['spec_sha']==digest(read(dest/'fit_spec.json')) and saved['target']=='same_original_clock_observation_pointwise18_body';model=saved['model'];heads[name]=model;bundle=bundles[name]
        n=next(str(m['n']) for m in meta if profiles[str(m['n'])]['profile']==name);ds=market[n];row=cache.rows[digest(ds)];Z=cache.enrich(ds,row['coords'],row['original16']);fact=read(dest/f'market_facts/{int(n):03}.json');head=BoundBodyHead(model,Z,[v['facts']['value'] for v in fact['observations']]);changed=install(bundle,head);oldlayers=clock_layers(bundle.previous.previous);newlayers=clock_layers(changed.previous.previous)
        for i in (0,2,3,4,5,6):
            left,right=oldlayers[i],newlayers[i]
            for k,v in vars(left).items():
                if k!='previous':assert getattr(right,k) is v or getattr(right,k)==v
        assert newlayers[1].clock_head is head and oldlayers[-1].original[0]['locator'] is newlayers[-1].original[0]['locator'] and bundle.TY_model is changed.TY_model
        identities[name]=dict(only_augmented_clock_head_changed=True,original16_locator_identical=True,all_DL_PT_LK_SF_TY_DN_models_and_parent_policies_identical=True,public_clock_matrix17_model_columns18=True)
    save(dest/'runtime_identity_controls.json',identities);pred={};sentinel=False
    with cache.scope():
        for m in meta:
            n=str(m['n']);name=profiles[n]['profile'];c=choices[n];b=base[n];path=dest/'full_receipts'/f'{n}.json'
            assert digest(market[n])==m['sha']==c['source_sha'] and m['cluster'] not in manifest[name]['train_clusters']
            if path.exists():
                r=read(path);assert (r['spec_sha'],r['source_sha'])==(spec_sha,m['sha']);a=r['prediction'];pred[n]=a;sentinel|=bool(a['replayed'] and a.get('unchanged_sentinel'));continue
            same=(c['bar'],c['direction'])==(b['bar'],b['direction']);check=same and not sentinel
            if same and not check:
                a=deepcopy(b);a.update(replayed=False,source_grading_sentinel=bool(a.get('unchanged_sentinel',False)),unchanged_sentinel=False,reused_from='current14_same_clock_all_downstream_dependencies_identical',source_grading_variant=ctl['variant'],research_variant=VERSION);raw=None
            else:
                row=cache.rows[m['sha']];Z=cache.enrich(market[n],row['coords'],row['original16']);fact=read(dest/f"market_facts/{m['n']:03}.json")
                raw=plain(predict(dict(dataset=market[n],sha256=m['sha']),bundles[name],heads[name],row['coords'],Z,fact))
                assert (raw['bar'],raw['direction'])==(c['bar'],c['direction']) and all(raw['clock_evidence_gate'][k]==v for k,v in c['gate'].items())
                a=dict(bar=raw['bar'],direction=raw['direction'],entry_sha=raw['entry_sha'],grades=raw['grades'],group=raw['research_horizon'],replayed=True,unchanged_sentinel=check,research_variant=raw['research_variant'])
                if check:
                    assert all(a[k]==b[k] for k in ('bar','direction','entry_sha','grades','group'));sentinel=True
                print('body actual full',n,'sentinel' if check else 'changed',[b['bar'],b['direction']],'->',[a['bar'],a['direction']],a['grades'],a['group'],flush=True)
            assert digest(Context.freeze(market[n],a['bar'],a['direction']).dataset)==a['entry_sha']
            save(path,dict(spec_sha=spec_sha,source_sha=m['sha'],n=m['n'],profile=name,prediction=a,sealed_clock_choice=c,raw_result=raw,grading_source=None if a['replayed'] else dict(path=ctl['predictions'],sha256=sha(ctl['predictions']),case=n),scope='Automatic clock/direction; original other heads and real gates. Only unchanged exact clock+all dependency identity permits full output reuse. Newly measured body18 is not teacher launch/DN label.'));pred[n]=a
    assert len(pred)==182 and sentinel;save(dest/'automatic_predictions.json',pred);report=flows(meta,cells,base,pred)
    assert [report['stats']['all'][k] for k in ('old_exact','old_flat','old_group')]==ctl['scores'];report['execution']=dict(actual_full=sum(a['replayed'] for a in pred.values()),same_clock_reused=sum(not a['replayed'] for a in pred.values()),actual_same_clock_sentinel=sum(bool(a['replayed'] and a.get('unchanged_sentinel')) for a in pred.values()),changed_clocks=sum((a['bar'],a['direction'])!=(base[n]['bar'],base[n]['direction']) for n,a in pred.items()),new_heads=5,old_models_refitted=0,unscored_slots=491,all50_validation_exposed=True);save(dest/'automatic_score.json',report)
    # Audit execution provenance from durable receipts, not copied flags.
    for m in meta:
        n=str(m['n']);r=read(dest/'full_receipts'/f'{n}.json');a=pred[n];assert r['prediction']==a
        if a['replayed']:
            raw=r['raw_result'];assert raw is not None and (raw['bar'],raw['direction'],raw['entry_sha'],raw['grades'],raw['research_horizon'])==(a['bar'],a['direction'],a['entry_sha'],a['grades'],a['group'])
        else:
            assert r['raw_result'] is None and not a['unchanged_sentinel'];assert all(a[k]==base[n][k] for k in ('bar','direction','entry_sha','grades','group'))
    verify();save(dest/'system_complete.json',dict(spec_sha=spec_sha,all_frozen_dependencies_exact=True,old_models_refitted=0,execution=report['execution'],main_adopted=False,actual_output_provenance_checked=182));print('body automatic score',report['stats'],report['execution'],'gains',dict(report['whole_gains']),'losses',dict(report['whole_losses']),'group gain',dict(report['group_gains']),'group loss',dict(report['group_losses']),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for n in ('study','source','out'):p.add_argument('--'+n,type=Path,required=True)
    run(**vars(p.parse_args()))
