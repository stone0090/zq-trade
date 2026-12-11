"""Full automatic matched C43 RBF22/23, unchanged clock and downstream heads."""
import argparse
from copy import deepcopy
from pathlib import Path
import joblib
from .audit import read,save
from .contracts import Context,digest,score_case
from .facts import plain
from .research_runtime_v14 import load
from .clock_cohort_coverage import clock_layers
from .parent_count_fit import DEST,ARMS,sha
from .parent_count_kernel import CountKernelJournal
from .parent_archived_rbf_runtime import ArchivedRBFParents
from .parent_evidence_runtime import predict,trace_prefixes,same_responses
from .parent_evidence_system_v2 import normalized,comparable
from .parent_evidence_clock_cache import CachedClockFacts
from .lk_ab_market_retention import score


def run(study,source,out):
    dest=out/DEST;spec=read(dest/'system_spec.json');spec_sha=digest(spec)
    def verify():
        for p,h in spec['frozen_sha256'].items():assert sha(p)==h,p
    verify();ctl=read(out/'active_research_control.json');assert ctl['scores']==[62,330,135]
    base=read(Path(ctl['predictions']));meta=read(study/'manifest.json');cells=read(study/'full-visits-cells.json');market=read(source/'读图行情.json');profiles=read(study/'learned-events.json');manifest=read(dest/'model_manifest.json');bundles={name:load(study,name) for name in manifest[ARMS[0]]};clock_cache=CachedClockFacts.from_files(out);prior=out/'父窗监督同样本全链对照';old_spec_sha=digest(read(prior/'system_spec_domain10.json'));archived=out/'存量父窗RBF全链补验';archived_sha=digest(read(archived/'system_spec.json'));comparators=[('C43LR',prior/'C_matched_explicit',old_spec_sha),('legacyRBF',archived,archived_sha),('legacyLR',prior/'A_full_legacy',old_spec_sha),('matchedLegacyLR',prior/'B_matched_legacy',old_spec_sha)]
    assert read(prior/'disabled_controls.json')['exact']
    save(dest/'disabled_control_reuse.json',dict(path=str(prior/'disabled_controls.json'),sha256=sha(prior/'disabled_controls.json'),exact=True,scope='Unchanged model=None branch does not invoke new ranking binding; prior actual3points+1full reused.'))
    rankings_all={};results={}
    with clock_cache.scope():
        for arm in ARMS:
            target=dest/arm;rankings={};shared={}
            for name,ref in manifest[arm].items():
                assert sha(ref['path'])==ref['sha256'];saved=joblib.load(ref['path']);b4=clock_layers(bundles[name].previous.previous)[-1]
                assert set(saved['train_clusters'])==set(ref['train_clusters'])==set(b4.original[0]['train_clusters'])
                rankings[name]=CountKernelJournal(saved['model'],ref['sha256'],target/'runtime_rank_cache'/name,spec_sha)
                shared[name]=ArchivedRBFParents(b4.pt['selector'],saved['model'],arm,rankings[name])
            rankings_all[arm]=rankings;pred={};sentinel=False
            for m in meta:
                n=str(m['n']);name=profiles[n]['profile'];s=shared[name];path=target/'full_receipts'/f'{n}.json'
                assert digest(market[n])==m['sha'] and m['cluster'] not in manifest[arm][name]['train_clusters']
                if path.exists():
                    r=read(path);assert (r['spec_sha'],r['source_sha'],r['profile'])==(spec_sha,m['sha'],name);a=r['prediction'];pred[n]=a;sentinel|=bool(a['replayed'] and a.get('unchanged_sentinel'));continue
                equal=None
                sources=list(comparators)
                if arm==ARMS[1]:sources.insert(0,(ARMS[0],dest/ARMS[0],spec_sha))
                for origin,folder,expected_sha in sources:
                    sp=folder/'full_receipts'/f'{n}.json';r=read(sp)
                    assert (r['spec_sha'],r['source_sha'],r['profile'])==(expected_sha,m['sha'],name)
                    if same_responses(market[n],r['parent_trace'],s):equal=(origin,sp,r);break
                check=equal is not None and not sentinel;s.calls=[]
                if equal is None or check:
                    raw=plain(predict(dict(dataset=market[n],sha256=m['sha']),bundles[name],s));a=normalized(raw)
                    a.update(replayed=True,unchanged_sentinel=check,research_variant=raw['research_variant'],parent_policy=arm)
                    trace=trace_prefixes(market[n],s);origin_path=None
                    if check:
                        assert comparable(a)==comparable(equal[2]['prediction']) and trace==equal[2]['parent_trace'];sentinel=True
                else:
                    origin,sp,r=equal;a=deepcopy(r['prediction']);a.update(replayed=False,source_grading_sentinel=bool(a.get('unchanged_sentinel',False)),unchanged_sentinel=False,reused_from_arm=origin,research_variant='modular-parent-evidence-trial-'+arm,parent_policy=arm)
                    trace=deepcopy(r['parent_trace']);raw=None;origin_path=str(sp)
                assert digest(Context.freeze(market[n],a['bar'],a['direction']).dataset)==a['entry_sha']
                keys=list(dict.fromkeys((c['input_sha'],c['side']) for c in trace['calls']));decisions=[deepcopy(s.decisions[k]) for k in keys]
                save(path,dict(spec_sha=spec_sha,source_sha=m['sha'],n=m['n'],profile=name,prediction=a,parent_trace=trace,parent_decisions=decisions,raw_result=raw,raw_reused_from=origin_path,scope='Automatic direction/clock, real shared parent and downstream reevaluation. Complete response trace equality alone permits reuse. Raw22 pool unchanged; explicit schema23 adds measured DLcount only; no independence certification.'))
                pred[n]=a
                save(dest/'kernel_execution.json',dict(profiles={aa:{k:dict(counts=v.counts,events=v.events) for k,v in rr.items()} for aa,rr in rankings_all.items()},scope='Current session; durable journals retain all committed kernels across resumes.'))
                print('count full',arm,n,'actual' if a['replayed'] else 'complete-trace-reuse',a['bar'],a['direction'],a['grades'],a['group'],flush=True)
            assert len(pred)==182
            save(target/'automatic_predictions.json',pred);sc=score(meta,cells,base,pred);details=[]
            for m in meta:
                n=str(m['n']);a,b=pred[n],base[n];cs=[c for c in cells if c['n']==m['n']];x,y=score_case(b,cs),score_case(a,cs)
                if comparable(a)!=comparable(b):details.append(dict(n=m['n'],symbol=m['symbol'],split=m['split'],cluster=m['cluster'],old=b,new=a,old_exact=x['exact'],new_exact=y['exact'],old_hits=x['hits'],new_hits=y['hits'],reference_group=m['group']))
            actual=sum(a['replayed'] for a in pred.values());assert actual==182 or sentinel
            sc['all_changes_including_clock']=details;sc['execution']=dict(actual_full=actual,complete_trace_reused=182-actual,actual_same_trace_sentinel=sum(bool(a['replayed'] and a.get('unchanged_sentinel')) for a in pred.values()),clock_changed=sum((a['bar'],a['direction'])!=(base[n]['bar'],base[n]['direction']) for n,a in pred.items()),new_heads=5,unscored_slots=491)
            assert [sc['stats']['all'][k] for k in ('old_exact','old_flat','old_group')]==ctl['scores']
            save(target/'automatic_score.json',sc);save(target/'paired_vs_C43LR.json',score(meta,cells,read(prior/'C_matched_explicit/automatic_predictions.json'),pred))
            results[arm]=pred;print('count score',arm,sc['stats'],sc['execution'],flush=True)
    save(dest/'paired_count_single_factor.json',score(meta,cells,results[ARMS[0]],results[ARMS[1]]));verify()
    save(dest/'system_complete.json',dict(spec_sha=spec_sha,all_frozen_dependencies_exact=True,old_models_refitted=0,new_heads=10,full_cases_per_arm=182,main_adopted=False))


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for n in ('study','source','out'):p.add_argument('--'+n,type=Path,required=True)
    run(**vars(p.parse_args()))
