"""Frozen three-arm actual automatic parent study with resumable receipts.

Only complete equal parent-response traces authorize cross-arm full reuse.
Coordinates, grades and expected clocks never authorize that reuse.
"""
import argparse,hashlib,time
from copy import deepcopy
from pathlib import Path
import joblib
from .audit import read,save
from .contracts import Context,digest,score_case
from .facts import plain
from .clock_cohort_coverage import clock_layers
from .research_runtime_v14 import load
from .parent_market_pool import ParentMarketPool
from .parent_evidence_benchmark import ARMS
from .parent_evidence_runtime import point,predict,trace_prefixes,same_responses
from .parent_evidence_domain import DomainParents as EvidenceParents
from .lk_ab_market_retention import score


def normalized(r):
    return dict(bar=r['bar'],direction=r['direction'],entry_sha=r['entry_sha'],grades=r['grades'],group=r['research_horizon'])


def comparable(p):
    return {k:p[k] for k in ('bar','direction','entry_sha','grades','group')}


def run(study,source,out):
    dest=out/'父窗监督同样本全链对照';spec=read(dest/'system_spec_domain10.json');spec_sha=digest(spec);initial_spec_sha=digest(read(dest/'system_spec.json'))
    sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
    def verify():
        for p,h in spec['frozen_sha256'].items():assert sha(p)==h,p
    verify();ctl=read(out/'active_research_control.json');assert ctl['scores']==[62,330,135]
    meta=read(study/'manifest.json');profiles=read(study/'learned-events.json');market=read(source/'读图行情.json');cells=read(study/'full-visits-cells.json');base=read(Path(ctl['predictions']));points=read(Path(ctl['context_receipts']))['records'];manifest=read(dest/'model_manifest.json');names=sorted(manifest[ARMS[0]])
    bundles={n:load(study,n) for n in names};pools={n:ParentMarketPool() for n in names};bases={n:{} for n in names};selectors={n:clock_layers(bundles[n].previous.previous)[-1].pt['selector'] for n in names};shared={a:{} for a in ARMS}
    for arm in ARMS:
        for name,ref in manifest[arm].items():
            assert sha(ref['path'])==ref['sha256'];saved=joblib.load(ref['path']);b4=clock_layers(bundles[name].previous.previous)[-1];assert set(saved['train_clusters'])==set(b4.original[0]['train_clusters']);shared[arm][name]=EvidenceParents(selectors[name],saved['model'],arm,pools[name],bases[name])
    for m in meta:
        n=str(m['n']);assert digest(market[n])==m['sha'];b4=clock_layers(bundles[profiles[n]['profile']].previous.previous)[-1];assert m['cluster'] not in b4.original[0]['train_clusters']
    control_path=dest/'disabled_controls.json'
    if control_path.exists():
        control=read(control_path)
        if control['spec_sha']==initial_spec_sha:
            save(dest/'initial_unchecked_domain/disabled_controls.json',control);control.update(spec_sha=spec_sha,reused_control='New minimum-domain guard is never called in disabled model=None branch; all original frozen dependencies unchanged. No repeated full52.');save(control_path,control)
        assert control['spec_sha']==spec_sha
    else:
        disabled={n:EvidenceParents(selectors[n],pool=pools[n],base_cache=bases[n]) for n in names};controls=[]
        for n in (52,54,136):
            old=base[str(n)];key=f"{n}/{old['bar']}_{old['direction']}";p=points[key];name=profiles[str(n)]['profile'];r,f=point(market[str(n)],old['bar'],old['direction'],bundles[name],disabled[name]);fields=('input_sha','parent','rear','grades','pt_review','lk_AB15_observation')
            assert all(r[k]==p[k] for k in fields);controls.append(dict(n=n,fields=list(fields),input_sha=r['input_sha']))
        m=next(m for m in meta if m['n']==52);name=profiles['52']['profile'];raw=predict(dict(dataset=market['52'],sha256=m['sha']),bundles[name],disabled[name]);assert comparable(normalized(raw))==comparable(base['52']);save(control_path,dict(spec_sha=spec_sha,points=controls,actual_full=52,exact=True))
        print('disabled point/full controls passed',flush=True)
    all_receipts={};predictions={}
    for arm in ARMS:
        folder=dest/arm;receipts={};pred={};sentinel=False;started=time.perf_counter()
        for m in meta:
            n=str(m['n']);name=profiles[n]['profile'];s=shared[arm][name];path=folder/'full_receipts'/f'{n}.json'
            if path.exists():
                receipt=read(path)
                if receipt['spec_sha']==initial_spec_sha:
                    prior_path=dest/'initial_unchecked_domain'/arm/'full_receipts'/f'{n}.json'
                    if prior_path.exists():assert read(prior_path)==receipt
                    else:save(prior_path,receipt)
                    assert same_responses(market[n],receipt['parent_trace'],s),'Completed initial full requires changed-response handling'
                    receipt.update(spec_sha=spec_sha,migrated_completed_full=True,raw_migrated_from=str(prior_path),domain_revalidation='All complete original parent responses exact with existing10bar domain guard; no completed full replay.');save(path,receipt);s.calls=[]
                assert (receipt['spec_sha'],receipt['source_sha'],receipt['arm'])==(spec_sha,m['sha'],arm);assert digest(Context.freeze(market[n],receipt['prediction']['bar'],receipt['prediction']['direction']).dataset)==receipt['prediction']['entry_sha'];sentinel|=receipt['prediction'].get('unchanged_sentinel',False);receipts[n]=receipt;pred[n]=receipt['prediction'];continue
            equal=None
            for prior in ARMS[:ARMS.index(arm)]:
                candidate=all_receipts[prior][n]
                if same_responses(market[n],candidate['parent_trace'],s):equal=(prior,candidate);break
            check=equal is not None and not sentinel;s.calls=[]
            if equal is None or check:
                raw=plain(predict(dict(dataset=market[n],sha256=m['sha']),bundles[name],s));a=normalized(raw);a.update(replayed=True,unchanged_sentinel=check);trace=trace_prefixes(market[n],s)
                if check:
                    assert comparable(a)==comparable(equal[1]['prediction']);assert trace==equal[1]['parent_trace'];sentinel=True
                origin=None
            else:
                prior,candidate=equal;a=deepcopy(candidate['prediction']);a.update(replayed=False,unchanged_sentinel=False,reused_from_arm=prior);trace=deepcopy(candidate['parent_trace']);raw=None;origin=str(dest/prior/'full_receipts'/f'{n}.json')
            assert digest(Context.freeze(market[n],a['bar'],a['direction']).dataset)==a['entry_sha']
            keys=list(dict.fromkeys((c['input_sha'],c['side']) for c in trace['calls']));decisions=[deepcopy(s.decisions[k]) for k in keys];receipt=dict(spec_sha=spec_sha,source_sha=m['sha'],n=m['n'],arm=arm,profile=name,prediction=a,parent_trace=trace,parent_decisions=decisions,raw_result=raw,raw_reused_from=origin)
            save(path,receipt);receipts[n]=receipt;pred[n]=a;print('parent full',arm,n,'actual' if a['replayed'] else 'trace-reuse',a['bar'],a['direction'],a['grades'],flush=True)
        all_receipts[arm]=receipts;predictions[arm]=pred;save(folder/'automatic_predictions.json',pred);sc=score(meta,cells,base,pred);assert [sc['stats']['all'][k] for k in ('old_exact','old_flat','old_group')]==ctl['scores']
        # Include clock-only changes and explicit membership, which historical
        # grade-oriented change lists could omit.
        details=[]
        for m in meta:
            n=str(m['n']);a=pred[n];b=base[n];cs=[c for c in cells if c['n']==m['n']];x=score_case(b,cs);y=score_case(a,cs)
            if comparable(a)!=comparable(b):details.append(dict(n=m['n'],split=m['split'],reference_group=m['group'],old=b,new=a,old_exact=x['exact'],new_exact=y['exact'],clock_changed=(a['bar'],a['direction'])!=(b['bar'],b['direction']),group_gain=b['group']!=m['group'] and a['group']==m['group'],group_loss=b['group']==m['group'] and a['group']!=m['group']))
        sc['all_changes_including_clock']=details;sc['execution']=dict(actual_full=sum(a['replayed'] for a in pred.values()),trace_reused=sum(not a['replayed'] for a in pred.values()),unchanged_sentinel=sum(a.get('unchanged_sentinel',False) for a in pred.values()),migrated_completed_full=sum(r.get('migrated_completed_full',False) for r in receipts.values()),clock_changed=sum(r['clock_changed'] for r in details),elapsed_seconds=time.perf_counter()-started,scope='182 automatic directions/clocks; all50 validation exposed;491 slots unscored. Complete equal parent-response trace reuse only. Unknown windows are not certified correct.');save(folder/'automatic_score.json',sc);print('parent score',arm,dict(sc['stats']),sc['execution'],flush=True)
    paired=score(meta,cells,predictions[ARMS[1]],predictions[ARMS[2]]);save(dest/'paired_C_vs_B.json',paired);verify();save(dest/'system_complete.json',dict(spec_sha=spec_sha,arms=list(ARMS),all_frozen_files_exact=True,scope='Automatic outcomes only; no main adoption or new semantic/chart acceptance.'))


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for n in ('study','source','out'):p.add_argument('--'+n,type=Path,required=True)
    run(**vars(p.parse_args()))
