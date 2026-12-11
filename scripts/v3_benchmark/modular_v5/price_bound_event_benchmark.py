"""Same counter/parents/closed inputs: nearest vs all ORIGINAL peak objects.

The archive already contains every original peak object. Midpoint additions
are excluded. No old proposal generation, fitting or complete replay repeats.
Outputs are unselected facts/coverage, never automatic accuracy results.
"""
import argparse
from copy import deepcopy
from dataclasses import asdict
from pathlib import Path
from collections import Counter,defaultdict
from .audit import read,save
from .contracts import digest
from .parent_count_fit import sha
from .price_bound_events import ReactionEventLedger

DEST='价位对象启动确认事件假设'
ARMS=('nearest_original','all_original_peaks')


def clean(r):return {k:deepcopy(r[k]) for k in ('at','side','status','context_key','facts','spans')}


def original_pool(ds,old,archive):
    if old['market_sha']!=archive['market_sha'] or old['coords']!=archive['coords']:raise ValueError('Same frozen original input/pool required')
    rows=[];counts=Counter()
    for prior,aug in zip(old['observations'],archive['observations']):
        if (prior['at'],prior['side'],prior['context_key'],prior['status'],prior['facts']['value'])!=(aug['at'],aug['side'],aug['context_key'],aug['old_status'],aug['old_value']):raise ValueError('Archive original price facts differ')
        candidates=[v for v in aug['hypotheses'] if not v['new']]
        if len(candidates)!=aug['old_proposal_count'] or len(candidates)!=(prior['facts'].get('proposal_count',0)):raise ValueError('Complete original peak pool required')
        if not candidates:
            rows.append(clean(prior));continue
        f=prior['facts'];signature=lambda v:digest(dict(center=v['center'],band=v['band'],pivots=v['pivots']))
        selected=signature(dict(center=f['selected_center'],band=f['selected_band'],pivots=f['selected_pivots']));unique={signature(v):v for v in candidates}
        if selected not in unique:raise ValueError('Original nearest object missing from unchanged pool')
        for key,v in unique.items():
            r=clean(prior)
            if key!=selected:
                sign=1 if prior['side']=='long' else -1
                r['facts'].update(selected_center=v['center'],selected_band=v['band'],selected_pivots=v['pivots'],value=float(sign*(ds['bars'][prior['at']]['Close']-v['center'])/f['prior40_unit']))
            rows.append(r)
        counts['measured_coordinates']+=1;counts['original_peak_rows']+=len(candidates);counts['unique_original_objects']+=len(unique);counts['added_midpoint_objects_used']+=0
    return rows,counts


def summary(r):
    objs=r['facts']['hypotheses'];landmarks=[o['landmarks'].get('center') for o in objs if o['retreat_complete'] is not None];landmarks=[v for v in landmarks if v is not None]
    return dict(points=1,with_objects=bool(objs),objects=len(objs),with_retreat=any(o['retreat_complete'] is not None for o in objs),with_center_first3=any(v['within_first3'] for v in landmarks),with_center_expired=any(v['expired_first3'] for v in landmarks),with_body_passage=any(v['first_body_passage'] is not None for v in landmarks),with_gap_passage=any(v['first_gap_open_beyond'] is not None for v in landmarks),with_parent_overlap=any(v['first_touch_overlaps_raw_parent'] for v in landmarks))


def run(study,source,out):
    dest=out/DEST;spec=read(dest/'measurement_spec.json');spec_sha=digest(spec)
    def verify():
        for p,h in spec['frozen_sha256'].items():assert sha(p)==h,p
    verify();meta=read(study/'manifest.json');market=read(source/'读图行情.json');receipts={};counts=defaultdict(Counter);pools=Counter();shared_checked=0
    for m in meta:
        n=str(m['n']);ds=market[n];assert digest(ds)==m['sha'];p=out/f'入口几何反应价距离_单位化并列/market_facts/{m["n"]:03}.json';a=out/f'时点价带中心交集候选/market_facts/{m["n"]:03}.json';old=read(p);archive=read(a);assert archive['old_fact_cache_sha']==sha(p);path=dest/'market_event_facts'/f'{m["n"]:03}.json'
        if path.exists():
            r=read(path);assert (r['spec_sha'],r['market_sha'],r['price_cache_sha'],r['archive_cache_sha'])==(spec_sha,m['sha'],sha(p),sha(a));receipts[n]=r;continue
        original,pc=original_pool(ds,old,archive);pools.update(pc);ledgers={ARMS[0]:ReactionEventLedger(ds,[clean(o) for o in old['observations']]),ARMS[1]:ReactionEventLedger(ds,original)};ledgers[ARMS[1]].prefixes=ledgers[ARMS[0]].prefixes;records=[];common=0
        for coord in old['coords']:
            at,side=coord[:2];ctx=ledgers[ARMS[0]].prefix(at,side);answers={arm:asdict(ledger.assess(ctx)) for arm,ledger in ledgers.items()};x,y=[{o['object_id']:o for o in answers[arm]['facts']['hypotheses']} for arm in ARMS];assert set(x)<=set(y)
            for key in x:
                for field in ('parent','band','center','pivots','reaction_prefix_sha','retreat_complete','landmarks'):assert x[key][field]==y[key][field],(n,at,field)
                common+=1
            records.append(dict(at=at,side=side,input_sha=digest(ctx.dataset),answers=answers))
            for arm,r in answers.items():
                for scope in ('all',m['split']):counts[arm+'/'+scope].update(summary(r))
        shared_checked+=common;r=dict(spec_sha=spec_sha,market_sha=m['sha'],coords=old['coords'],price_cache_sha=sha(p),archive_cache_sha=sha(a),pool_counts=pc,common_object_event_exact=common,records=records,scope='Ungraded/unselected closed events only. All-original changes only discarding vs retaining ORIGINAL peak objects. Midpoints excluded, raw parents and counter fixed.');save(path,r);receipts[n]=r
        print('price bound events',n,len(records),'common exact',common,flush=True)
    # Recompute cheap summary arithmetic from durable outputs, not new facts.
    counts=defaultdict(Counter);pools=Counter();shared_checked=0
    for m in meta:
        r=receipts[str(m['n'])];pools.update(r['pool_counts']);shared_checked+=r['common_object_event_exact']
        for point in r['records']:
            for arm,answer in point['answers'].items():
                for scope in ('all',m['split']):counts[arm+'/'+scope].update(summary(answer))
    assert counts[ARMS[0]+'/all']['points']==counts[ARMS[1]+'/all']['points']==15001
    save(dest/'market_measurements_sealed.json',dict(spec_sha=spec_sha,counts=counts,pool_counts=pools,common_object_events_exact=shared_checked,new_grade_predictions=0,new_models=0,full_replays=0,scope='All market-only hypotheses sealed before reading any reference clocks. Coverage is not accuracy; no clock or grade selection.'))
    cells=read(study/'full-visits-cells.json');ctl=read(out/'active_research_control.json');base=read(Path(ctl['predictions']));refs=defaultdict(Counter);details=[];focus=[]
    for m in meta:
        n=str(m['n']);points={(r['at'],r['side']):r for r in receipts[n]['records']};cs=[c for c in cells if c['n']==m['n']];clocks=sorted(set((c['at'],c['side']) for c in cs));coherent=len(clocks)==1;target=clocks[0] if coherent else None;r=points.get(target);oldclock=base[n]['bar'],base[n]['direction'];oldaligned=all(oldclock==(c['at'],c['side']) for c in cs);group='current_clock_aligned' if oldaligned else 'current_clock_not_aligned'
        for arm in ARMS:
            s=summary(r['answers'][arm]) if r is not None else {};z=dict(cases=1,coherent=coherent,target_in_pool=r is not None,**{k:v for k,v in s.items() if k!='points'})
            for scope in ('all',m['split'],m['split']+'/'+group):refs[arm+'/'+scope].update(z)
        if m['split']=='development' and not oldaligned and r is not None:details.append(dict(n=m['n'],reference=list(target),old_clock=list(oldclock),summaries={arm:summary(r['answers'][arm]) for arm in ARMS},points=r))
        if m['n'] in (18,33,50,56,127,174):
            targetpoint=r;doc=read(source/f'{m["n"]:03}_逐维精读.json');assert digest(doc)==m['annotation_sha'];focus.append(dict(n=m['n'],target=target,annotation_sha=m['annotation_sha'],notes={k:doc[k] for k in ('pt_note','dn_note')},point=targetpoint))
    save(dest/'reference_evidence_coverage.json',dict(stats=refs,development_clock_errors=details,focus=focus,automatic_main_scores=ctl['scores'],new_automatic_variant=None,scope='GT clocks/notes used only after market seal, for evidence coverage. No top-k/oracle/pool count is automatic accuracy. No reference object supplied to event producer. Five multiple-clock cases retained.50validation exposed,491unscored.'))
    verify();save(dest/'measurement_complete.json',dict(spec_sha=spec_sha,all_dependencies_exact=True,points_per_arm=15001,common_object_events_exact=shared_checked,new_models=0,new_grade_predictions=0,actual_full_replays=0,main_adopted=False));print('price event evidence',dict(counts),'reference',dict(refs),'common',shared_checked,flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for n in ('study','source','out'):p.add_argument('--'+n,type=Path,required=True)
    run(**vars(p.parse_args()))
