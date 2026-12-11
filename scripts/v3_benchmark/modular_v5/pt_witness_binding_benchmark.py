"""Pool by witness-binding 2x2, reusing the completed no-binding arms."""
import argparse
import hashlib
from pathlib import Path
from collections import Counter,defaultdict
from .audit import read,save
from .facts import plain
from .contracts import digest
from .pt_witness_binding import review,predict
from .research_runtime_v8 import load
from .research_runtime_v3 import context_scope
from .clock_parent_span_benchmark import verify_sources
from .lk_ab_market_retention import score


def run(study,source,out):
    dest=out/'PT价格对象与反证绑定2x2';spec=read(dest/'spec.json');verification=spec
    if (dest/'corrected_execution.json').exists():
        execution=read(dest/'corrected_execution.json');assert execution['design_spec_sha']==digest(spec);frozen=dict(spec['frozen_sha256'])
        for r in execution['corrections']:
            assert frozen.pop(r['current'])==r['original_sha256'];frozen[r['archive']]=r['original_sha256'];assert hashlib.sha256(Path(r['current']).read_bytes()).hexdigest()==r['current_sha256']
        verification={**spec,'frozen_sha256':frozen}
    verify_sources(verification)
    ctl=read(out/'active_research_control.json');assert ctl['scores']==[55,316,133]
    meta=read(study/'manifest.json');by={m['n']:m for m in meta};market=read(source/'读图行情.json');profiles=read(study/'learned-events.json');cells=read(study/'full-visits-cells.json');base=read(Path(ctl['predictions']));points=read(Path(ctl['context_receipts']))['records']
    bundles={name:load(study,name) for name in {r['profile'] for r in profiles.values()}};known=[('primary_recipe8',base),('reaction_pool_any_witness',read(out/'PT独立退离价格候选/automatic_predictions.json'))];summary={}
    for pool in ('old','reaction'):
        folder=dest/pool;cache=folder/'partial_context_reviews.json';reviews=read(cache) if cache.exists() else {};checks=Counter()
        for key,p in points.items():
            n=int(key.split('/')[0]);b4=bundles[profiles[str(n)]['profile']].previous.previous.previous;assert by[n]['cluster'] not in b4.pt['train_sources']
            if key not in reviews:
                with context_scope(b4):g,t=review(market[str(n)],p['at'],p['side'],p['pre_pt'],b4.pt,b4.stop,pool,True,'candidate',0)
                reviews[key]=plain(dict(grades=g,trace=t));save(cache,reviews)
            t=reviews[key]['trace'].get('PT_object_binding',{});checks['contexts']+=1
            for r in t.get('checks',[]):
                checks['legacy_protection_checks']+=1
                if r['status']=='measured':checks['overlap' if r['facts']['allow_legacy_protection'] else 'disjoint_rejected']+=1
        save(folder/'context_reviews.json',reviews);save(folder/'binding_checks.json',checks)
        given=defaultdict(Counter)
        for m in meta:
            cs=[c for c in cells if c['n']==m['n']];hits=[reviews[f"{m['n']}/{c['at']}_{c['side']}"]['grades'][c['dim']]==c['reference'] for c in cs]
            for scope in ('all',m['split']):given[scope].update(cases=1,cells=len(cs),exact=all(hits),flat=sum(hits))
        save(folder/'given_context_score.json',dict(stats=given,scope='Supplied reference clocks only; not automatic acceptance.'))
        path=folder/'partial_automatic_predictions.json';pred=read(path) if path.exists() else {};sentinel=any(r.get('unchanged_sentinel') for r in pred.values())
        for m in meta:
            key=str(m['n'])
            if key in pred:continue
            b=base[key];point=f"{key}/{b['bar']}_{b['direction']}";grades=reviews[point]['grades'];same=next(((name,p[key]) for name,p in known if p[key]['grades']==grades),None);check=same is not None and not sentinel
            if same and not check:r={**same[1],'replayed':False,'reused_from':same[0]}
            else:
                result=predict(dict(dataset=market[key],sha256=m['sha']),bundles[profiles[key]['profile']],pool)
                assert (result['bar'],result['direction'],result['entry_sha'],result['grades'])==(b['bar'],b['direction'],b['entry_sha'],grades)
                if check:assert result['research_horizon']==same[1]['group'];sentinel=True
                r=dict(bar=result['bar'],direction=result['direction'],grades=result['grades'],group=result['research_horizon'],entry_sha=result['entry_sha'],replayed=True,unchanged_sentinel=check,pt_review=result['pt_review']);print('full',pool,m['n'],flush=True)
            pred[key]=r;save(path,pred)
        save(folder/'automatic_predictions.json',pred);scores=score(meta,cells,base,pred);save(folder/'automatic_score.json',scores);summary[pool]=dict(automatic=scores['stats'],given_clock=given,binding_checks=checks);known.append((pool+'_binding',pred));print('score',pool,scores['stats'],flush=True)
    save(dest/'summary.json',summary);verify_sources(verification)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('study','source','out'):p.add_argument(arg,type=Path)
    run(**vars(p.parse_args()))
