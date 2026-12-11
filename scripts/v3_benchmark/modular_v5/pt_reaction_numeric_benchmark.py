"""Numerical precision factor for new proposals; keep the completed body-qualified control."""
import argparse
from pathlib import Path
from collections import Counter,defaultdict
from .audit import read,save
from .facts import plain
from .pt_reaction_numeric import review,predict
from .pt_retained_body import measure
from .research_runtime_v8 import load
from .research_runtime_v3 import context_scope
from .contracts import Context
from .clock_parent_span_benchmark import verify_sources
from .lk_ab_market_retention import score


def run(study,source,out):
    dest=out/'PT新增反应候选数值稳定性';spec=read(dest/'spec.json');verify_sources(spec)
    ctl=read(out/'active_research_control.json');assert ctl['scores']==[55,316,133]
    meta=read(study/'manifest.json');by={m['n']:m for m in meta};market=read(source/'读图行情.json');profiles=read(study/'learned-events.json');cells=read(study/'full-visits-cells.json');base=read(Path(ctl['predictions']));points=read(Path(ctl['context_receipts']))['records'];previous=read(out/'PT留收线反证开盘实体资格/context_reviews.json')
    bundles={name:load(study,name) for name in {r['profile'] for r in profiles.values()}};path=dest/'partial_context_reviews.json';reviews=read(path) if path.exists() else {};observations={}
    for key,p in points.items():
        n=int(key.split('/')[0]);b4=bundles[profiles[str(n)]['profile']].previous.previous.previous;assert by[n]['cluster'] not in b4.pt['train_sources']
        proof=previous[key]['trace'].get('retained_wick_proof')
        if proof:
            r=measure(Context.freeze(market[str(n)],p['at'],p['side']),proof);observations[key]=dict(algorithm=r.algorithm,context_key=r.context_key,facts=r.facts,spans=r.spans)
        if key in reviews:continue
        with context_scope(b4):g,t=review(market[str(n)],p['at'],p['side'],p['pre_pt'],b4.pt,b4.stop)
        reviews[key]=plain(dict(grades=g,trace=t));save(path,reviews)
    save(dest/'context_reviews.json',reviews);save(dest/'protection_observations.json',observations)
    save(dest/'sealed_grade_changes.json',dict(changes=[dict(key=k,old=previous[k]['grades'],new=r['grades']) for k,r in reviews.items() if r['grades']!=previous[k]['grades']],scope='All market decisions sealed before reference scoring; no training or threshold search.'))
    path=dest/'partial_automatic_predictions.json';pred=read(path) if path.exists() else {};sentinel=any(r.get('unchanged_sentinel') for r in pred.values())
    for m in meta:
        key=str(m['n'])
        if key in pred:continue
        old=base[key];point=f"{key}/{old['bar']}_{old['direction']}";grades=reviews[point]['grades'];same=grades==old['grades'];check=same and not sentinel
        if same and not check:r={**old,'replayed':False,'reused_from':'recipe8_same_assembly_grades'}
        else:
            result=predict(dict(dataset=market[key],sha256=m['sha']),bundles[profiles[key]['profile']]);assert (result['bar'],result['direction'],result['entry_sha'],result['grades'])==(old['bar'],old['direction'],old['entry_sha'],grades)
            if check:assert result['research_horizon']==old['group'];sentinel=True
            r=dict(bar=result['bar'],direction=result['direction'],grades=result['grades'],group=result['research_horizon'],entry_sha=result['entry_sha'],replayed=True,unchanged_sentinel=check,pt_review=result['pt_review']);print('full',m['n'],flush=True)
        pred[key]=r;save(path,pred)
    save(dest/'automatic_predictions.json',pred);scores=score(meta,cells,base,pred);save(dest/'automatic_score.json',scores)
    given=defaultdict(Counter)
    for m in meta:
        cs=[c for c in cells if c['n']==m['n']];hits=[reviews[f"{m['n']}/{c['at']}_{c['side']}"]['grades'][c['dim']]==c['reference'] for c in cs]
        for scope in ('all',m['split']):given[scope].update(cases=1,cells=len(cs),exact=all(hits),flat=sum(hits))
    save(dest/'given_context_score.json',dict(stats=given,scope='Supplied reference clocks only; not automatic acceptance.'));verify_sources(spec);print('automatic',scores['stats'],flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('study','source','out'):p.add_argument(arg,type=Path)
    run(**vars(p.parse_args()))
