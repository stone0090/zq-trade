"""Closed original-parent source2x2, strict cache baseline, no new grades."""
import argparse
from copy import deepcopy
from dataclasses import asdict
from pathlib import Path
from collections import Counter,defaultdict
from .audit import read,save
from .contracts import Context,digest
from .parent_count_fit import sha
from .reaction_history_source import measure_from_parent_cache,ARMS
from .price_bound_events_v2 import ReactionEventLedger

DEST='价位历史截断与测试峰资格2x2'


def clean(o):return {k:deepcopy(o[k]) for k in ('at','side','status','context_key','facts','spans')}


def event_summary(answer):
    objs=answer['facts']['hypotheses'];centers=[o['landmarks']['center'] for o in objs if 'center' in o['landmarks']]
    return dict(with_event_objects=bool(objs),event_objects=len(objs),with_first3=any(v['within_first3'] for v in centers),with_actual_contact=any(v['first_range_contact'] is not None for v in centers),with_parent_overlap=any(v['first_reach_overlaps_raw_parent'] for v in centers))


def run(study,source,out):
    dest=out/DEST;spec=read(dest/'source_spec.json');spec_sha=digest(spec)
    def verify():
        for p,h in spec['frozen_sha256'].items():assert sha(p)==h,p
    verify();meta=read(study/'manifest.json');market=read(source/'读图行情.json');allreceipts={};sentinels=set()
    for m in meta:
        n=str(m['n']);ds=market[n];assert digest(ds)==m['sha'];path=dest/'source_facts'/f'{m["n"]:03}.json';rp=out/f'入口启动前原父窗长度/market_facts/{m["n"]:03}.json';op=out/f'入口几何反应价距离_单位化并列/market_facts/{m["n"]:03}.json';ap=out/f'时点价带中心交集候选/market_facts/{m["n"]:03}.json';ep=out/f'价位对象启动确认事件假设/market_event_facts_v2/{m["n"]:03}.json'
        if path.exists():
            r=read(path);assert (r['spec_sha'],r['market_sha'],r['raw_cache_sha'],r['old_price_cache_sha'],r['archive_sha'],r['prior_event_sha'])==(spec_sha,m['sha'],sha(rp),sha(op),sha(ap),sha(ep));sentinels.update(r['event_exact_input_sentinels']);allreceipts[n]=r;continue
        raw,old,archive,events=read(rp),read(op),read(ap),read(ep);assert raw['coords']==old['coords']==archive['coords']==events['coords'];assert raw['market_sha']==old['market_sha']==archive['market_sha']==m['sha'];assert archive['old_fact_cache_sha']==sha(op);records=[];observations={arm:[] for arm in ARMS};base_rows={};poolchecked=0
        for coord,parent_observation,old_observation,archived in zip(raw['coords'],raw['observations'],old['observations'],archive['observations']):
            at,side=coord[:2];ctx=Context.freeze(ds,at,side);r=measure_from_parent_cache(ctx,parent_observation);baseline=r['arms']['original'];assert baseline['observation']==clean(old_observation),(n,at,side,'baseline price mismatch');originals=[dict(center=c['center'],band=c['band'],pivots=c['pivots']) for c in baseline['candidates']];cached=[{k:c[k] for k in ('center','band','pivots')} for c in archived['hypotheses'] if not c['new']];assert originals==cached,(n,at,side,'baseline pool mismatch');poolchecked+=len(originals)
            seed_prices={v['center'] for v in r['seed_pool']}
            for arm,a in r['arms'].items():
                assert a['candidates'][:len(baseline['candidates'])]==baseline['candidates']
                for c in a['candidates']:assert c['center'] in seed_prices and len(c['pivots'])>=3 and not c['history']['standard_PT_certified'] and not c['history']['experience_rule_certified']
                observations[arm].append(a['observation'])
            base_rows[at,side]=baseline['observation'];records.append(dict(at=at,side=side,input_sha=digest(ctx.dataset),source=r))
        ledgers={arm:ReactionEventLedger(ds,observations[arm]) for arm in ARMS if arm!='original'};indexes={arm:{(o['at'],o['side']):o for o in rows} for arm,rows in observations.items()};old_events={(r['at'],r['side']):r['answers']['nearest_original'] for r in events['records']};case_sentinels=[];actual=Counter();reused=Counter()
        for point in records:
            at,side=point['at'],point['side'];ctx=Context.freeze(ds,at,side);point['events']={'original':deepcopy(old_events[at,side])};point['event_provenance']={'original':'completed_phase81_v2_exact_baseline'}
            for arm,ledger in ledgers.items():
                exact=all(indexes[arm].get((j,side))==base_rows.get((j,side)) for j in range(max(0,at-3),at+1));check=exact and arm not in sentinels
                if exact and not check:answer=deepcopy(old_events[at,side]);origin='completed_phase81_v2_exact_source_window';reused[arm]+=1
                else:
                    answer=asdict(ledger.assess(ctx));origin='new_source_event_counter';actual[arm]+=1
                    if check:assert answer==old_events[at,side];sentinels.add(arm);case_sentinels.append(arm);origin='actual_same_source_event_sentinel'
                point['events'][arm]=answer;point['event_provenance'][arm]=origin
        r=dict(spec_sha=spec_sha,market_sha=m['sha'],coords=raw['coords'],raw_cache_sha=sha(rp),old_price_cache_sha=sha(op),archive_sha=sha(ap),prior_event_sha=sha(ep),baseline_price_contexts_exact=len(records),baseline_original_candidate_rows_exact=poolchecked,event_exact_input_sentinels=case_sentinels,actual_new_event_counters=actual,phase81_events_reused=reused,records=records,scope='All original hypotheses exact prefix. Source2x2 only; fixed parent/seeds,3pivots/retreat. Penetrated/recovered price hypothesis never grants PT grade/entry. No new grading/model/clock decisions.');save(path,r);allreceipts[n]=r;print('history sources',n,len(records),'original candidates',poolchecked,'new events',dict(actual),flush=True)
    counts=defaultdict(Counter);execution=Counter();pool=0
    for m in meta:
        r=allreceipts[str(m['n'])];pool+=r['baseline_original_candidate_rows_exact'];execution.update({f'event_actual/{a}':n for a,n in r['actual_new_event_counters'].items()});execution.update({f'phase81_reused/{a}':n for a,n in r['phase81_events_reused'].items()})
        for point in r['records']:
            original=point['source']['arms']['original']['observation']
            for arm,a in point['source']['arms'].items():
                observed=a['observation'];f=observed['facts'];selected=next((c for c in a['candidates'] if c['object_signature']==a['chosen_object_signature']),None);summary=dict(points=1,price_observed=observed['status']=='measured',candidates=len(a['candidates']),new_hypotheses=sum(not c['is_original'] for c in a['candidates']),value_changed=f['value']!=original['facts']['value'],newly_observed=original['status']!='measured' and observed['status']=='measured',observed_lost=original['status']=='measured' and observed['status']!='measured',selected_recovered_history=selected is not None and selected['history']['state']=='closing_penetration_then_recovery',selected_arrival_only_depth=selected is not None and any(w['depth_only_met_in_arrival_bar'] for w in selected['pair_witnesses']),selected_pair_witness_failure=selected is not None and not selected['proposed_pair_checks_all'],**event_summary(point['events'][arm]))
                for scope in ('all',m['split']):counts[arm+'/'+scope].update(summary)
    assert all(counts[a+'/all']['points']==15001 and counts[a+'/all']['observed_lost']==0 for a in ARMS);assert len(sentinels)==3
    save(dest/'market_sources_sealed.json',dict(spec_sha=spec_sha,source_counts=counts,execution=execution,baseline15001pricefacts_exact=True,baseline_original_candidate_rows_exact=pool,phase81_baseline_event_counters_replayed=0,source_event_sameinput_sentinels=3,new_models=0,new_automatic_predictions=0,scope='Source/market/event facts sealed before scorer clocks. Source coverage is not accuracy; standard/experience qualification unresolved.'))
    cells=read(study/'full-visits-cells.json');ctl=read(out/'active_research_control.json');pred=read(Path(ctl['predictions']));refs=defaultdict(Counter);details=[]
    for m in meta:
        n=str(m['n']);r=allreceipts[n];by={(p['at'],p['side']):p for p in r['records']};cs=[c for c in cells if c['n']==m['n']];clocks=sorted(set((c['at'],c['side']) for c in cs));target=clocks[0] if len(clocks)==1 else None;point=by.get(target);aligned=all((pred[n]['bar'],pred[n]['direction'])==(c['at'],c['side']) for c in cs)
        for arm in ARMS:
            summary=dict(cases=1,coherent=len(clocks)==1,target_in_pool=point is not None)
            if point is not None:summary.update(price_observed=point['source']['arms'][arm]['observation']['status']=='measured',**event_summary(point['events'][arm]))
            for scope in ('all',m['split'],m['split']+('/aligned' if aligned else '/not_aligned')):refs[arm+'/'+scope].update(summary)
        if point is not None and m['split']=='development' and (not aligned or m['n'] in (18,33,50,56,127,174)):details.append(dict(n=m['n'],reference=target,old_clock=[pred[n]['bar'],pred[n]['direction']],old_clock_aligned=aligned,point=point))
    save(dest/'reference_source_coverage.json',dict(stats=refs,development_details=details,automatic_main_scores=ctl['scores'],new_automatic_variant=None,scope='Scorer-only after market seal, all50validation exposed,491unscored,5multiple clocks retained. No reference parent/price/clock used by sourceproducer. No automatic accuracy/adoption claim.'));verify();save(dest/'source_complete.json',dict(spec_sha=spec_sha,all_dependencies_exact=True,points_per_arm=15001,baseline15001pricefacts_exact=True,baseline_original_candidates_exact=pool,new_models=0,new_automatic_predictions=0,full_replays=0));print('history source stats',dict(counts),'reference stats',dict(refs),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for n in ('study','source','out'):p.add_argument('--'+n,type=Path,required=True)
    run(**vars(p.parse_args()))
