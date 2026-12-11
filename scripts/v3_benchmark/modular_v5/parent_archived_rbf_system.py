"""Complete automatic evaluation of existing RBF parent heads, no new fitting."""
import argparse,hashlib
from copy import deepcopy
from pathlib import Path
from collections import Counter
import joblib
from .audit import read,save
from .contracts import Context,digest,score_case
from .facts import plain
from .research_runtime_v14 import load
from .clock_cohort_coverage import clock_layers
from .parent_kernel_journal import JournaledKernelRankings
from .parent_archived_rbf_runtime import ArchivedRBFParents
from .parent_evidence_runtime import predict,trace_prefixes,same_responses
from .parent_evidence_system_v2 import normalized,comparable
from .parent_evidence_clock_cache import CachedClockFacts
from .lk_ab_market_retention import score

ARM='archived_RBF_fixed22'
PRIOR_ARMS=('A_full_legacy','B_matched_legacy','C_matched_explicit')


def run(study,source,out):
    dest=out/'存量父窗RBF全链补验';prior=out/'父窗监督同样本全链对照';spec=read(dest/'system_spec.json');spec_sha=digest(spec);sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
    def verify():
        for p,h in spec['frozen_sha256'].items():assert sha(p)==h,p
    verify();ctl=read(out/'active_research_control.json');assert ctl['scores']==[62,330,135];base=read(Path(ctl['predictions']));meta=read(study/'manifest.json');cells=read(study/'full-visits-cells.json');market=read(source/'读图行情.json');profiles=read(study/'learned-events.json');manifest=read(dest/'model_manifest.json');bundles={n:load(study,n) for n in manifest};rankings={};shared={}
    for name,ref in manifest.items():
        assert sha(ref['path'])==ref['sha256'];saved=joblib.load(ref['path']);b4=clock_layers(bundles[name].previous.previous)[-1];assert set(saved['train_clusters'])==set(ref['train_clusters'])==set(b4.original[0]['train_clusters']);rankings[name]=JournaledKernelRankings(saved['model'],ref['sha256'],dest/'runtime_rank_cache'/name,spec_sha);shared[name]=ArchivedRBFParents(b4.pt['selector'],saved['model'],ARM,rankings[name])
    for r in read(dest/'inference_cache.json')['records']:
        name=r['profile'];assert r['head_sha']==manifest[name]['sha256'];rows=[(v['span'],v['features22']) for v in r['rows']];rankings[name].add_prediction(r['input_sha'],r['side'],rows,r['prediction'],r['origin'])
    assert read(prior/'disabled_controls.json')['exact'];save(dest/'disabled_control_reuse.json',dict(path=str(prior/'disabled_controls.json'),sha256=sha(prior/'disabled_controls.json'),scope='Same model=None DomainParents branch never invokes the new rank binding. Old3actualpoints+1full exact control reused; no repeated baseline run. New binding restoration tested separately.'))
    old_spec_sha=digest(read(prior/'system_spec_domain10.json'));pred={};sentinel=False;clock_cache=CachedClockFacts.from_files(out)
    with clock_cache.scope():
        for m in meta:
            n=str(m['n']);name=profiles[n]['profile'];s=shared[name];path=dest/'full_receipts'/f'{n}.json';assert digest(market[n])==m['sha'];assert m['cluster'] not in manifest[name]['train_clusters']
            if path.exists():
                r=read(path);assert (r['spec_sha'],r['source_sha'])==(spec_sha,m['sha']);a=r['prediction'];pred[n]=a;sentinel|=bool(a['replayed'] and a.get('unchanged_sentinel'));continue
            equal=None
            for arm in PRIOR_ARMS:
                source_path=prior/arm/'full_receipts'/f'{n}.json';r=read(source_path);assert r['spec_sha']==old_spec_sha and r['source_sha']==m['sha']
                if same_responses(market[n],r['parent_trace'],s):equal=(arm,source_path,r);break
            check=equal is not None and not sentinel;s.calls=[]
            if equal is None or check:
                raw=plain(predict(dict(dataset=market[n],sha256=m['sha']),bundles[name],s));a=normalized(raw);a.update(replayed=True,unchanged_sentinel=check,research_variant=raw['research_variant'],parent_policy=ARM);trace=trace_prefixes(market[n],s);origin=None
                if check:
                    assert comparable(a)==comparable(equal[2]['prediction']);assert trace==equal[2]['parent_trace'];sentinel=True
            else:
                arm,source_path,r=equal;a=deepcopy(r['prediction']);a.update(replayed=False,source_grading_sentinel=bool(a.get('unchanged_sentinel',False)),unchanged_sentinel=False,reused_from_arm=arm,research_variant='modular-parent-evidence-trial-'+ARM,parent_policy=ARM);trace=deepcopy(r['parent_trace']);raw=None;origin=str(source_path)
            assert digest(Context.freeze(market[n],a['bar'],a['direction']).dataset)==a['entry_sha'];keys=list(dict.fromkeys((c['input_sha'],c['side']) for c in trace['calls']));decisions=[deepcopy(s.decisions[k]) for k in keys];save(path,dict(spec_sha=spec_sha,source_sha=m['sha'],n=m['n'],profile=name,prediction=a,parent_trace=trace,parent_decisions=decisions,raw_result=raw,raw_reused_from=origin,scope='RBF automatic parent requests; complete equal response trace only authorizes full-output reuse. All original grading heads and clock fixed; no GT/runtime reference windows.'));pred[n]=a
            save(dest/'kernel_execution.json',dict(profiles={k:dict(counts=v.counts,events=v.events) for k,v in rankings.items()},scope='This worker session. Durable new-kernel cache records retain earlier committed inference on resume. 115 archived inference entries loaded without reranking.'))
            print('archived RBF full',n,'actual' if a['replayed'] else 'complete-trace-reuse',a['bar'],a['direction'],a['grades'],a['group'],flush=True)
    assert len(pred)==182;save(dest/'automatic_predictions.json',pred);sc=score(meta,cells,base,pred);details=[]
    for m in meta:
        n=str(m['n']);a,b=pred[n],base[n];cs=[c for c in cells if c['n']==m['n']];x,y=score_case(b,cs),score_case(a,cs)
        if comparable(a)!=comparable(b):details.append(dict(n=m['n'],symbol=m['symbol'],split=m['split'],cluster=m['cluster'],old=b,new=a,old_exact=x['exact'],new_exact=y['exact'],old_hits=x['hits'],new_hits=y['hits'],reference_group=m['group']))
    actual=sum(a['replayed'] for a in pred.values());reused=182-actual;assert reused==0 or sentinel;sc['all_changes_including_clock']=details;sc['execution']=dict(actual_full=actual,complete_trace_reused=reused,actual_same_trace_sentinel=sum(bool(a['replayed'] and a.get('unchanged_sentinel')) for a in pred.values()),clock_changed=sum((a['bar'],a['direction'])!=(base[n]['bar'],base[n]['direction']) for n,a in pred.items()),new_fits=0,unscored_slots=491);assert [sc['stats']['all'][k] for k in ('old_exact','old_flat','old_group')]==ctl['scores'];save(dest/'automatic_score.json',sc);linear=read(prior/'A_full_legacy/automatic_predictions.json');paired=score(meta,cells,linear,pred);assert [paired['stats']['all'][k] for k in ('old_exact','old_flat','old_group')]==[52,319,126];save(dest/'paired_vs_weighted_LR.json',paired);verify();save(dest/'system_complete.json',dict(spec_sha=spec_sha,all_frozen_dependencies_exact=True,models_refitted=0,main_adopted=False));print('archived RBF score',sc['stats'],sc['execution'],'vsLR',paired['stats'],flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for n in ('study','source','out'):p.add_argument('--'+n,type=Path,required=True)
    run(**vars(p.parse_args()))
