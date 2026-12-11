"""First bind signed short inputs to existing market parents and frozen heads."""
import argparse
from pathlib import Path
from dataclasses import asdict
from copy import deepcopy
from collections import Counter
import numpy as np
from .audit import read,save
from .contracts import Context,digest
from .facts import plain
from .pt_signed_input import SignedPTInputProducer
from .pt_signed_grade import assess
from .research_runtime_v8 import load
from .clock_parent_span_benchmark import verify_sources


def run(study,source,out):
    dest=out/'PT空头有向输入';spec=read(dest/'spec.json');verify_sources(spec);ctl=read(out/'active_research_control.json');assert ctl['scores']==[55,316,133]
    meta=read(study/'manifest.json');by={m['n']:m for m in meta};market=read(source/'读图行情.json');profiles=read(study/'learned-events.json');points=read(Path(ctl['context_receipts']))['records'];base=read(Path(ctl['predictions']));names=sorted({p['profile'] for p in profiles.values()});bundles={n:load(study,n).previous.previous.previous for n in names};producer=SignedPTInputProducer();receipts={};checks=Counter()
    for key,p in points.items():
        if p['side']!='short':continue
        n=int(key.split('/')[0]);name=profiles[str(n)]['profile'];b=bundles[name];assert by[n]['cluster'] not in b.pt['train_sources'];ctx=Context.freeze(market[str(n)],p['at'],'short');assert digest(ctx.dataset)==p['input_sha'];r=assess(ctx,producer,b.pt['selector'],b.pt['grader'])
        assert list(r.spans.get('parent_hypothesis',()))==p['parent']
        receipts[key]=plain(asdict(r));checks[r.status]+=1
    # Seal all module observations before reference labels are scored.
    save(dest/'module_receipts.json',dict(records=receipts,scope='19 current short market contexts; no GT bounds or grade entered input production'))
    long_checks=[]
    for n in [23,28,52,67,146]:
        key=str(n);a=base[key];ctx=Context.freeze(market[key],a['bar'],a['direction']);assert ctx.side=='long';b=bundles[profiles[key]['profile']]
        old=producer.original.produce(ctx,b.pt['selector']);new=producer.produce(ctx,b.pt['selector']);assert old==new
        p=points[f"{key}/{a['bar']}_{a['direction']}"];assert list(new.spans['parent_hypothesis'])==p['parent']
        probability=float(b.pt['grader'].predict_proba([new.facts['vector']])[0,list(b.pt['grader'].classes_).index('B')]);frozen=p['pt_review'].get('prob')
        if frozen is not None:assert abs(probability-frozen)<1e-10;checks['long_current_probability_equivalence']+=1
        long_checks.append(dict(n=n,exact_module_result_equal=True,parent_equal=True,probability_B=probability,frozen_probability_B=frozen));checks['long_controls']+=1
    save(dest/'long_controls.json',long_checks);mirror=[]
    for n in [47,49,77,104,164]:
        short_keys=[k for k in receipts if k.startswith(f'{n}/')];key=short_keys[0];p=points[key];ds=market[str(n)];name=profiles[str(n)]['profile'];b=bundles[name];at=p['at'];ctx=Context.freeze(ds,at,'short');a=producer.produce(ctx,b.pt['selector'],'legacy','expanded');offset=3*max(r['High'] for r in ctx.dataset['bars']);reflected=deepcopy(ctx.dataset)
        for bar in reflected['bars']:
            oo,hh,ll,cc=[bar[k] for k in ['Open','High','Low','Close']];bar.update(Open=offset-oo,High=offset-ll,Low=offset-hh,Close=offset-cc)
        long=producer.produce(Context.freeze(reflected,at,'long'),b.pt['selector'],'legacy','expanded')
        assert a.spans==long.spans and a.facts['selected_coords']==long.facts['selected_coords']
        np.testing.assert_allclose(a.facts['vector'],long.facts['vector'],rtol=1e-9,atol=1e-9);assert abs(a.facts['selected_center']-(offset-long.facts['selected_center']))<1e-9
        later=deepcopy(ds)
        for bar in later['bars'][at+1:]:
            for k in ['Open','High','Low','Close']:bar[k]=bar[k]*7+19
        frozen=producer.produce(Context.freeze(later,at,'short'),b.pt['selector'],'legacy','expanded');assert a==frozen
        mirror.append(dict(n=n,at=at,all66_mirror_equal=True,price_center_mapped_back=True,original_parent_and_selected_visits_equal=True,later_bars_not_visible=True));checks['real_mirror_and_cutoff_controls']+=1
    save(dest/'mirror_and_cutoff_controls.json',mirror);cells=read(study/'full-visits-cells.json');rows=[];stats=Counter()
    for c in cells:
        if c['dim']!='pt' or c['side']!='short':continue
        key=f"{c['n']}/{c['at']}_short";r=receipts[key];assert r['context_key']==Context.freeze(market[str(c['n'])],c['at'],'short').key
        rows.append(dict(n=c['n'],split=by[c['n']]['split'],reference=c['reference'],old_status='legacy_selector_supports_long_only',new_status=r['status'],new_grade=r['grade'],probabilities=r['facts'].get('probabilities'),assembly_PT=points[key]['grades']['pt'],input_sha=c['input_sha']))
        stats.update(total=1,measured=r['status']=='graded',correct=r['grade']==c['reference'])
    assert len(receipts)==19 and stats['total']==3;save(dest/'given_short_PT_score.json',dict(stats=stats,rows=rows,scope='Only3 existing short PT references. Independent A/B module output, not actual gated182-case automatic acceptance. No C/S inference.'))
    save(dest/'input_verification.json',checks);verify_sources(spec);print('inputs',dict(checks),'given shortPT',dict(stats),rows,flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('study','source','out'):p.add_argument(arg,type=Path)
    run(**vars(p.parse_args()))
