"""No-fit two-arm qualification of only recipe11's additional DL C veto."""
import argparse
from pathlib import Path
from collections import Counter,defaultdict
import numpy as np
from .audit import read,save
from .contracts import Context,digest
from .facts import plain
from .dl_same_band_bridge import produce,predict,POLICIES
from .research_runtime_v11 import load,VERSION
from .research_runtime_v3 import context_scope
from .clock_parent_span_benchmark import verify_sources
from .lk_ab_market_retention import score


def run(study,source,out):
    dest=out/'DL同价带跨九十根证据';spec=read(dest/'spec.json');verify_sources(spec);ctl=read(out/'active_research_control.json');assert ctl['variant']==VERSION and ctl['scores']==[58,314,135]
    oldctl=read(out/'preserved_controls/recipe10_before_phase47.json');oldpoints=read(Path(oldctl['context_receipts']))['records'];oldpred=read(Path(oldctl['predictions']));points=read(Path(ctl['context_receipts']))['records'];base=read(Path(ctl['predictions']));assert points.keys()==oldpoints.keys();meta=read(study/'manifest.json');by={m['n']:m for m in meta};profiles=read(study/'learned-events.json');market=read(source/'读图行情.json');bundles={name:load(study,name) for name in {r['profile'] for r in profiles.values()}}
    path=dest/'partial_market_facts.json';facts=read(path) if path.exists() else {}
    for key,p in points.items():
        if key in facts:continue
        n=key.split('/')[0];bundle=bundles[profiles[n]['profile']];b4=bundle.previous.previous.previous.previous.previous.previous;assert by[int(n)]['cluster'] not in b4.original[0]['train_clusters'];ctx=Context.freeze(market[n],p['at'],p['side']);assert digest(ctx.dataset)==p['input_sha']
        with context_scope(b4):r=produce(ctx,b4.pt['selector'])
        facts[key]=plain(dict(context_key=ctx.key,input_sha=p['input_sha'],status=r.status,facts=r.facts,spans=r.spans));save(path,facts)
    save(dest/'market_facts.json',facts);save(dest/'facts_sealed.json',dict(contexts=len(facts),measured=sum(r['status']=='measured' for r in facts.values()),scope='All grade-free market facts sealed before policy comparison or score. Same numerical price bridge, not certified structural continuity.'))
    cells=read(study/'full-visits-cells.json');summary={}
    for policy in POLICIES:
        folder=dest/policy;reviews={}
        for key,p in points.items():
            f=facts[key];q=f['status']=='measured' and f['facts']['policies'][policy]['supports_bridge'];old=oldpoints[key];chosen=old if q else p;DL=old['grades']['dl'] if q else p['grades']['dl'];assert old['raw_heads']['dl'] in ('C','S') and p['raw_heads']['dl'] in ('C','S')
            reviews[key]=dict(input_sha=p['input_sha'],at=p['at'],side=p['side'],parent=p['parent'],rear=p['rear'],grades=chosen['grades'],pt_review=chosen['pt_review'],DL=DL,bridge_supported=q,reused_from='recipe10' if q else 'recipe11',restored_DL=old['grades']['dl']=='S' and p['grades']['dl']=='C' and q)
        save(folder/'context_reviews.json',reviews);save(folder/'branches_sealed.json',dict(contexts=len(reviews),restored_DL=[k for k,r in reviews.items() if r['restored_DL']],new_fits=0))
        path=folder/'partial_automatic_predictions.json';pred=read(path) if path.exists() else {}
        # Exercise restored old S, ordinary new C, stale-old-object C, failed-open gap, missing short PT.
        for m in meta:
            n=str(m['n'])
            if n in pred:continue
            p=base[n];pk=f"{n}/{p['bar']}_{p['direction']}";r=reviews[pk];chosen=oldpred[n] if r['bridge_supported'] else p;assert chosen['grades']==r['grades']
            if m['n'] in (30,105,120,138,104):
                actual=predict(dict(dataset=market[n],sha256=m['sha']),bundles[profiles[n]['profile']],policy);assert (actual['bar'],actual['direction'],actual['entry_sha'],actual['grades'],actual['research_horizon'])==(p['bar'],p['direction'],p['entry_sha'],chosen['grades'],chosen['group']);receipt=actual['DL_band_bridge'];assert all(receipt[k]==facts[pk][k] for k in ['input_sha','context_key','status','facts','spans']);a=dict(bar=actual['bar'],direction=actual['direction'],entry_sha=actual['entry_sha'],grades=actual['grades'],group=actual['research_horizon'],pt_review=actual['pt_review'],DL_band_bridge=receipt,replayed=True,semantic_sentinel=True);print('full',policy,n,flush=True)
            else:a={**chosen,'replayed':False,'reused_from':r['reused_from']}
            pred[n]=a;save(path,pred)
        save(folder/'automatic_predictions.json',pred);scores=score(meta,cells,base,pred);save(folder/'automatic_score.json',scores);given=defaultdict(Counter)
        for m in meta:
            cs=[c for c in cells if c['n']==m['n']];hits=[reviews[f"{m['n']}/{c['at']}_{c['side']}"]['grades'][c['dim']]==c['reference'] for c in cs]
            for scope in ['all',m['split']]:given[scope].update(cases=1,cells=len(cs),exact=all(hits),flat=sum(hits))
        save(folder/'given_context_score.json',dict(stats=given,scope='Supplied-reference-clock diagnostic only.'));summary[policy]=dict(automatic=scores['stats'],given=given);print('score',policy,scores['stats'],flush=True)
    save(dest/'summary.json',dict(arms=summary,control=[58,314,135],scope='Only new empirical DL veto qualification changes; all75 model files and original C unchanged. No independent onset claim.'));verify_sources(spec)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for n in ['study','source','out']:p.add_argument(n,type=Path)
    run(**vars(p.parse_args()))
