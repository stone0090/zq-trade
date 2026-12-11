"""Refresh closed-clock diagnostics separately from automatic acceptance."""
import argparse
from pathlib import Path
from collections import Counter,defaultdict
from .audit import read,save
from .contracts import Context,score_case,digest
from .facts import plain
from .research_runtime_v5 import load,VERSION
from .lk_saved_candidate import bound_measure,pick
from .lk_posthead import enrich,candidate_scope
from .entry_assessment import assess


def run(study,source,out):
    old=read(out/'当前逐维上下文/receipts.json');market=read(source/'读图行情.json');profiles=read(study/'learned-events.json');meta=read(study/'manifest.json');by={m['n']:m for m in meta}
    bundles={n:load(study,n) for n in sorted({r['profile'] for r in profiles.values()})};records={};counts=Counter()
    dest=out/'LK浅层当前逐维上下文';path=dest/'partial_receipts.json'
    if path.exists():records=read(path)
    for key,p in old['records'].items():
        if key in records:continue
        n=int(key.split('/')[0]);b=bundles[profiles[str(n)]['profile']];ctx=Context.freeze(market[str(n)],p['at'],p['side'],p['parent']);assert digest(ctx.dataset)==p['input_sha']
        obs=enrich(bound_measure(ctx,b.lk_kernel),ctx.dataset['bars'],ctx.side);hook=p['initial_assembly']['lk'];new=pick(b.lk_model,obs,hook)
        if new==hook:r={**p,'reused_from':'verified_V4_point_identical_score_entry_hook'}
        else:
            with candidate_scope(b.lk_model,b.lk_kernel):r=assess(Context.freeze(ctx.dataset,p['at'],p['side']),b.previous)
            assert (r['input_sha'],r['parent'],r['rear'])==(p['input_sha'],p['parent'],p['rear']);r['reused_from']=None
        if obs:
            probabilities=b.lk_model.predict_proba([list(obs['facts'].values())])[0];proposal=dict(status='measured',supported_classes=list(b.lk_model.classes_),probabilities=[float(v) for v in probabilities],standalone_grade=str(b.lk_model.classes_[probabilities.argmax()]),observation=obs)
        else:proposal=dict(status='missing_evidence',supported_classes=list(b.lk_model.classes_))
        r.update(recipe=VERSION,raw_heads_role='Original compatibility heads before the additional LK score-entry adapter; not newLK standalone outputs',lk_candidate=dict(**proposal,old_assembly_hook=hook,new_assembly_hook=new,confidence_backoff=.65))
        records[key]=plain(r);save(path,records)
    automatic=read(out/'LK固定14事实浅层分级/automatic_predictions.json')
    for m in meta:
        key=str(m['n']);p=automatic[key];point=records[f"{key}/{p['bar']}_{p['direction']}"];assert point['grades']==p['grades'];assert m['cluster'] not in bundles[profiles[key]['profile']].previous.original[0]['train_clusters'];counts['automatic_grade_equivalence']+=1
    cells=read(study/'full-visits-cells.json');stats=defaultdict(Counter);dims=defaultdict(Counter)
    for m in meta:
        cs=[c for c in cells if c['n']==m['n']];hits=[]
        for c in cs:
            r=records[f"{c['n']}/{c['at']}_{c['side']}"];assert r['input_sha']==c['input_sha'];correct=r['grades'][c['dim']]==c['reference'];hits.append(correct);dims[c['dim']].update(total=1,correct=correct)
        for scope in ('all',m['split']):stats[scope].update(cases=1,cells=len(cs),all_reference_points_correct=all(hits),flat_correct=sum(hits))
    counts.update(contexts=len(records),reused=sum(bool(r['reused_from']) for r in records.values()),new_context_assessments=sum(not bool(r['reused_from']) for r in records.values()))
    save(dest/'receipts.json',dict(recipe=VERSION,records=records,checks=counts,warning='Supplied-clock diagnostic only; parent is market-derived. Raw compatibility heads, standaloneLK proposal and actual assembly are separate.'))
    save(dest/'given_context_score.json',dict(recipe=VERSION,stats=stats,dimensions=dims,checks=counts,scope='Diagnostic at each frozen reference clock; never substitutes for182 automatic acceptance',unscored_items=491));print(dict(stats),dict(counts),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('study','source','out'):p.add_argument(arg,type=Path)
    run(**vars(p.parse_args()))
