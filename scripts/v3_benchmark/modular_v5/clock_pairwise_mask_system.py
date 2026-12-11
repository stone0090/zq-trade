"""Actual complete recipe14 chain for sealed paired-clock selections."""
import argparse,hashlib
from pathlib import Path
import joblib
from .audit import read,save
from .contracts import Context,digest,score_case
from .facts import plain
from .research_runtime_v14 import load
from .clock_cohort_coverage import clock_layers
from .parent_evidence_clock_cache import CachedClockFacts
from .clock_pairwise_mask_runtime import install,predict
from .lk_ab_market_retention import score


def run(study,source,out):
    dest=out/'定位同图成对18列缺证方向';spec=read(dest/'system_spec.json');spec_sha=digest(spec);sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
    def verify():
        for p,h in spec['frozen_sha256'].items():assert sha(p)==h,p
    verify();ctl=read(out/'active_research_control.json');assert ctl['scores']==[62,330,135];base=read(Path(ctl['predictions']));prior_path=out/'定位同图成对17列排序/audited_automatic_predictions.json';prior=read(prior_path);meta=read(study/'manifest.json');cells=read(study/'full-visits-cells.json');market=read(source/'读图行情.json');profiles=read(study/'learned-events.json');manifest=read(dest/'model_manifest.json');choices=read(dest/'sealed_market_choices.json');bundles={n:load(study,n) for n in manifest};heads={};identities={}
    for name,ref in manifest.items():
        assert sha(ref['path'])==ref['sha256'];saved=joblib.load(ref['path']);assert saved['spec_sha']==digest(read(dest/'fit_spec.json')) and saved['target']=='within_chart_pairwise_clock_preference18_availability';heads[name]=saved['model'];bundle=bundles[name];changed=install(bundle,heads[name]);oldlayers=clock_layers(bundle.previous.previous);newlayers=clock_layers(changed.previous.previous)
        for i in (0,2,3,4,5,6):
            # Rebuilt containers retain the model/data objects. Only b10's
            # augmented clock head is replaced; its old16 locator is fixed.
            left,right=oldlayers[i],newlayers[i]
            for k,v in vars(left).items():
                if k!='previous':assert getattr(right,k) is v or getattr(right,k)==v
        assert newlayers[1].clock_head.model is heads[name];assert oldlayers[-1].original[0]['locator'] is newlayers[-1].original[0]['locator'];assert bundle.TY_model is changed.TY_model;identities[name]=dict(only17_clock_head_replaced=True,old16_locator_identical=True,TY_DL_PT_LK_SF_DN_models_identical=True)
    save(dest/'runtime_identity_controls.json',identities);cache=CachedClockFacts.from_files(out);pred={};sentinel=False
    with cache.scope():
        for m in meta:
            n=str(m['n']);name=profiles[n]['profile'];c=choices[n];b=base[n];path=dest/'full_receipts'/f'{n}.json';assert digest(market[n])==m['sha']==c['source_sha'];assert m['cluster'] not in clock_layers(bundles[name].previous.previous)[-1].original[0]['train_clusters']
            if path.exists():
                receipt=read(path);assert receipt['spec_sha']==spec_sha and receipt['source_sha']==m['sha'];a=receipt['prediction'];pred[n]=a;sentinel|=a.get('unchanged_sentinel',False);continue
            source_result=None
            if (c['bar'],c['direction'])==(b['bar'],b['direction']):source_result=(b,ctl['predictions'],'current14')
            elif (c['bar'],c['direction'])==(prior[n]['bar'],prior[n]['direction']):source_result=(prior[n],str(prior_path),'completed_pair17')
            same=source_result is not None;check=same and not sentinel
            if same and not check:a={**source_result[0],'replayed':False,'unchanged_sentinel':False,'clock_trial_actual_sentinel':False,'source_grading_sentinel':bool(source_result[0].get('unchanged_sentinel',False)),'reused_from':source_result[2]+'_identical_selected_clock_and_all_other_models','source_grading_variant':source_result[0].get('research_variant',ctl['variant']),'research_variant':'modular-within-chart-clock-pairwise18-mask-trial'};raw=None
            else:
                raw=plain(predict(dict(dataset=market[n],sha256=m['sha']),bundles[name],heads[name]));assert (raw['bar'],raw['direction'])==(c['bar'],c['direction']);assert all(raw['clock_evidence_gate'][k]==v for k,v in c['gate'].items());a=dict(bar=raw['bar'],direction=raw['direction'],entry_sha=raw['entry_sha'],grades=raw['grades'],group=raw['research_horizon'],replayed=True,unchanged_sentinel=check,research_variant=raw['research_variant'])
                if check:assert (a['bar'],a['direction'],a['entry_sha'],a['grades'],a['group'])==(source_result[0]['bar'],source_result[0]['direction'],source_result[0]['entry_sha'],source_result[0]['grades'],source_result[0]['group']);sentinel=True
                print('paired clock full',n,'sentinel' if check else 'changed',b['bar'],b['direction'],'->',a['bar'],a['direction'],a['grades'],a['group'],flush=True)
            assert digest(Context.freeze(market[n],a['bar'],a['direction']).dataset)==a['entry_sha'];receipt=dict(spec_sha=spec_sha,source_sha=m['sha'],n=m['n'],prediction=a,sealed_clock_choice=c,raw_result=raw,grading_source=None if a['replayed'] else dict(path=source_result[1],case=n,variant=source_result[2]),scope='Automatic selected clock. Same-clock grading reuse only after immutable dependency identity and actual full sentinel. Paired preference scores are fresh, not borrowed prior metadata.');save(path,receipt);pred[n]=a
    assert len(pred)==182 and sentinel;save(dest/'automatic_predictions.json',pred);sc=score(meta,cells,base,pred);assert [sc['stats']['all'][k] for k in ('old_exact','old_flat','old_group')]==ctl['scores'];details=[]
    for m in meta:
        n=str(m['n']);a,b=pred[n],base[n];cs=[c for c in cells if c['n']==m['n']];x,y=score_case(b,cs),score_case(a,cs)
        if any(a[k]!=b[k] for k in ('bar','direction','grades','group')):details.append(dict(n=m['n'],symbol=m['symbol'],split=m['split'],cluster=m['cluster'],old=b,new=a,old_exact=x['exact'],new_exact=y['exact'],old_hits=x['hits'],new_hits=y['hits'],reference_group=m['group']))
    sc['all_changes_including_clock']=details;sc['execution']=dict(actual_full=sum(a['replayed'] for a in pred.values()),same_clock_reused=sum(not a['replayed'] for a in pred.values()),actual_same_clock_sentinel=sum(a.get('unchanged_sentinel',False) for a in pred.values()),changed_clocks=sum((a['bar'],a['direction'])!=(base[n]['bar'],base[n]['direction']) for n,a in pred.items()),unscored_slots=491,scope='182 automatic clocks/directions and final grades/groups. All50validation exposed;5multi-clock cases retained.');save(dest/'automatic_score.json',sc);save(dest/'paired_vs_pair17.json',score(meta,cells,prior,pred));verify();save(dest/'system_complete.json',dict(spec_sha=spec_sha,all_frozen_dependencies_exact=True,main_adopted=False));print('paired clock automatic',sc['stats'],sc['execution'],flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for n in ('study','source','out'):p.add_argument('--'+n,type=Path,required=True)
    run(**vars(p.parse_args()))
