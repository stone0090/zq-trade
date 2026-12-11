"""Append only grade-free reaction price proposals; keep all fitted heads fixed."""
import argparse
from pathlib import Path
from collections import Counter
import numpy as np
from .audit import read,save
from .contracts import Context,digest
from .facts import plain
from . import pt_reaction_candidates as proposal
from .pt_reaction_candidates_runtime import candidate_scope,predict
from .research_runtime_v8 import load
from .research_runtime_v3 import context_scope
from .pt_retained_witness import review
from .lk_ab_market_retention import score
from .clock_parent_span_benchmark import verify_sources
from v5_band_diagnostic import auto_band
from v5_excursion_band_rank import distance


def run(study,source,out):
    dest=out/'PT独立退离价格候选';spec=read(dest/'spec.json');verify_sources(spec)
    ctl=read(out/'active_research_control.json');assert ctl['scores']==[55,316,133]
    meta=read(study/'manifest.json');by={m['n']:m for m in meta};market=read(source/'读图行情.json');profiles=read(study/'learned-events.json');cells=read(study/'full-visits-cells.json')
    base=read(Path(ctl['predictions']));points=read(Path(ctl['context_receipts']))['records'];objects=read(out/'PT对象完整启动前截止/assessment_legacy/context_reviews.json')
    bundles={name:load(study,name) for name in {r['profile'] for r in profiles.values()}};rows={};checks=Counter()
    existing=dest/'partial_context_reviews.json';reviews=read(existing) if existing.exists() else {}
    for key,p in points.items():
        n=int(key.split('/')[0]);b4=bundles[profiles[str(n)]['profile']].previous.previous.previous
        assert by[n]['cluster'] not in b4.pt['train_sources']
        ctx=Context.freeze(market[str(n)],p['at'],p['side']);obj=objects[key]['trace'].get('PT_object')
        if obj and obj['status']=='measured':
            f=obj['facts'];parent=obj['spans']['market_parent'];launch=f['launch_hypothesis'];old=proposal.original_prepare(ctx.dataset,f"{p['at']}_{p['side']}",parent=parent,wick=True)
            oldoptions,unit=old;oldrank=b4.pt['selector'].predict([o['x'] for o in oldoptions]);oi=int(np.argsort(oldrank)[0]);assert oldoptions[oi]['center']==f['selected_center']
            pair,added=proposal.expanded_pair(ctx,parent,launch);options,_=pair
            assert options[:len(oldoptions)]==oldoptions;checks['old_candidate_prefix_preserved']+=1
            rank=b4.pt['selector'].predict([o['x'] for o in options]);newindex=int(np.argsort(rank)[0]);end=min(parent[1],ctx.at-1);prior=auto_band(ctx.dataset['bars'][parent[0]:end+1]);half=(prior[1]-prior[0])/2
            proof=p['pt_review'].get('witness');proposals=proposal.proposals(ctx,parent,launch)
            if proof and 'algorithm' not in proof:
                best=max(proposals,key=lambda w:(len(w['pivots']),w['pivots'][-1]),default=None)
                assert best is not None and best['band']==proof['band'] and best['pivots']==proof['pivots'];checks['frozen_legacy_witness_reproduced']+=1
            rows[key]=plain(dict(input_sha=digest(ctx.dataset),parent=parent,launch=launch,old_center=f['selected_center'],new_center=options[newindex]['center'],
                old_coords=oldoptions[oi]['coords'],new_coords=options[newindex]['coords'],old_count=len(oldoptions),added=added,
                choices=[dict(center=o['center'],coords=o['coords'],old_score=float(oldrank[i]) if i<len(oldrank) else None,new_score=float(rank[i]),band=[o['center']-half,o['center']+half]) for i,o in enumerate(options)]))
            checks.update(added_options=len(added),contexts_with_added_options=bool(added),selected_center_changes=rows[key]['old_center']!=rows[key]['new_center'])
        if key in reviews:continue
        if p['side']!='long':r=dict(grades=p['grades'],trace=p['pt_review'],reused=True)
        else:
            with context_scope(b4),candidate_scope():g,t=review(market[str(n)],p['at'],p['side'],p['pre_pt'],b4.pt,b4.stop,True,'candidate',0)
            r=plain(dict(grades=g,trace=t,reused=False))
        reviews[key]=r;save(existing,reviews)
    save(dest/'market_price_objects.json',rows);save(dest/'context_reviews.json',reviews)
    save(dest/'choices_sealed.json',dict(contexts=len(rows),changes=[k for k,r in rows.items() if r['old_center']!=r['new_center']],scope='Market choices sealed before comparing reference bands or scoring grades.'))
    # Frozen reference bands are diagnostics only, never producer/selector inputs.
    reference=read(out.parent/'连续性核验/整理中断与承接/主价带中心及宽度隔离回放.json')['rows'];coverage=[]
    for ref in reference:
        n=ref['n'];cs=[c for c in cells if c['n']==n and c['dim']=='pt'];assert len(cs)==1
        key=f"{n}/{cs[0]['at']}_{cs[0]['side']}"
        if key not in rows:continue
        r=rows[key];band=ref['arms']['given_both']['band'];oldchoices=r['choices'][:r['old_count']]
        coverage.append(dict(key=key,split=by[n]['split'],band=band,old_selected_inside=distance(r['old_center'],band)==0,new_selected_inside=distance(r['new_center'],band)==0,
            old_candidate_coverage=any(distance(o['center'],band)==0 for o in oldchoices),new_candidate_coverage=any(distance(o['center'],band)==0 for o in r['choices'])))
    save(dest/'reference_band_coverage.json',dict(rows=coverage,stats={k:sum(r[k] for r in coverage) for k in ['old_selected_inside','new_selected_inside','old_candidate_coverage','new_candidate_coverage']},denominator=len(coverage),scope='Same accepted machine parent at frozen PT reference clocks. These stored development bands are not teacher truth; no band enters proposals.'))
    path=dest/'partial_automatic_predictions.json';pred=read(path) if path.exists() else {};sentinel=any(r.get('unchanged_sentinel') for r in pred.values())
    for m in meta:
        key=str(m['n'])
        if key in pred:continue
        old=base[key];point=f"{key}/{old['bar']}_{old['direction']}";grades=reviews[point]['grades'];same=grades==old['grades'];check=same and not sentinel
        if same and not check:r={**old,'replayed':False,'reused_from':'recipe8_same_PT_assembly_grades'}
        else:
            result=predict(dict(dataset=market[key],sha256=m['sha']),bundles[profiles[key]['profile']])
            assert (result['bar'],result['direction'],result['entry_sha'],result['grades'])==(old['bar'],old['direction'],old['entry_sha'],grades)
            if check:assert result['research_horizon']==old['group'];sentinel=True
            r=dict(bar=result['bar'],direction=result['direction'],grades=result['grades'],group=result['research_horizon'],entry_sha=result['entry_sha'],replayed=True,unchanged_sentinel=check,pt_review=result['pt_review'])
            print('full',m['n'],flush=True)
        pred[key]=r;save(path,pred)
    save(dest/'automatic_predictions.json',pred);scores=score(meta,cells,base,pred);save(dest/'automatic_score.json',scores);save(dest/'checks.json',checks)
    verify_sources(spec);print('checks',checks,flush=True);print('automatic',scores['stats'],flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('study','source','out'):p.add_argument(arg,type=Path)
    run(**vars(p.parse_args()))
