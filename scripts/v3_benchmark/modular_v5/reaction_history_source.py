"""Fixed ORIGINAL price seeds; crossed-history x test-peak eligibility facts.

All original hypotheses remain an exact prefix. Added objects are unrated,
including penetrated/recovered histories; they cannot certify standard PT,
parent independence, valid entry or a teacher-defined experience exception.
"""
from copy import deepcopy
import numpy as np
from scipy.signal import find_peaks
from .contracts import Context,digest,MARKET_KEYS
from .clock_reaction_price_tie import select_nearest
from .pt_reaction_numeric import EPS

ARMS={'original':(False,False),'recovered_history':(True,False),'small_test_peaks':(False,True),'recovered_and_small_tests':(True,True)}


def frame(context,parent):
    sign=1 if context.side=='long' else -1;start,end=parent;bars=context.dataset['bars'];keys=('High','Low','Close') if sign>0 else ('Low','High','Close')
    raw=sign*np.asarray([[b[k] for b in bars[start:end+1]] for k in keys]);rh,rl,rc=raw;unit=max(float(np.median(rh-rl)),1e-8);anchor=float(np.median(rc));h,l,c=np.round((raw-anchor)/unit,9);seeds=find_peaks(h,prominence=1-EPS)[0]
    return dict(sign=sign,start=start,end=end,bars=bars,rh=rh,h=h,l=l,c=c,unit=unit,anchor=anchor,seeds=seeds,all_peaks=find_peaks(h)[0],upper=float(np.quantile(c,.75)),reached=round((sign*bars[context.at]['High' if sign>0 else 'Low']-anchor)/unit,9),at=context.at)


def evaluate(f,seed,tests,recovered):
    h,l,c=f['h'],f['l'],f['c'];top=h[seed];lower,higher=float(top-.5),float(top+.5)
    if top<f['upper']-EPS or lower>f['reached']+EPS:return None
    previous=np.flatnonzero(c>higher+EPS);oldlast=int(previous[-1]) if len(previous) else -1
    returns=np.flatnonzero(c[oldlast+1:]<lower-EPS)+oldlast+1 if oldlast>=0 else np.asarray([],dtype=int)
    recovery=int(returns[0]) if len(returns) else None;last=-1 if recovered and recovery is not None else oldlast;sequence=[]
    for i in [int(i) for i in tests if i>last and lower-EPS<=h[i]<=higher+EPS]:
        if not sequence:sequence.append(i);continue
        j=sequence[-1]
        if np.any(h[j+1:i]<lower-EPS) and min(l[j:i+1])<=lower-2+EPS:sequence.append(i)
        elif h[i]>h[j]+EPS:sequence[-1]=i
    if len(sequence)<3:return None
    j=sequence[-1]
    if not np.any(h[j+1:]<lower-EPS) or min(l[j:])>lower-2+EPS:return None
    center=float(f['rh'][seed]);depths=[float(min(h[a],h[b])-min(l[a:b+1])) for a,b in zip(sequence,sequence[1:])];start=f['start'];unit=f['unit']
    legacy=dict(center=center,band=[center-unit/2,center+unit/2],pivots=[i+start for i in sequence],reaction_unit=unit,parent=[start,f['end']],launch=f['at'],min_retreat=min(depths),rule='frozen_geometry_numeric_grid1e-9units_v2')
    witnesses=[]
    for a,b in zip(sequence,sequence[1:]):
        below=np.flatnonzero(h[a+1:b]<lower-EPS)+a+1;prior=float(min(l[a:b]));full=float(min(l[a:b+1]));old_depth=full<=lower-2+EPS;prior_depth=prior<=lower-2+EPS
        witnesses.append(dict(from_pivot=a+start,to_pivot=b+start,fully_below_bar_before_arrival=int(below[0]+start) if len(below) else None,depth_before_arrival_units=float(lower-prior),depth_including_arrival_units=float(lower-full),depth_before_arrival_sufficient=prior_depth,depth_only_met_in_arrival_bar=old_depth and not prior_depth,original_pair_checks_pass=bool(len(below) and old_depth),intrabar_High_Low_order_known=False))
    sign=f['sign'];physical=dict(center=float(sign*center),band=sorted(float(sign*v) for v in legacy['band']),pivots=legacy['pivots'],parent=legacy['parent'],seed_at=int(seed+start),seed_is_original_1unit_peak=True)
    history=dict(last_closing_beyond=int(oldlast+start) if oldlast>=0 else None,first_closing_recovery_below=int(recovery+start) if recovery is not None else None,history_cutoff=int(last+start) if last>=0 else None,pre_penetration_pivots=[i+start for i in sequence if i<=oldlast],post_recovery_pivots=[] if recovery is None else [i+start for i in sequence if i>recovery],state='no_prior_closing_penetration' if oldlast<0 else 'closing_penetration_then_recovery' if recovery is not None else 'closing_penetration_without_recovery',standard_PT_certified=False,experience_rule_certified=False,scope='Closing penetration is not necessarily a body traversal. Historical recovery only proposes another price object; it never grants a standard/experience pass.')
    return dict(legacy=legacy,physical=physical,history=history,pair_witnesses=witnesses,proposed_pair_checks_all=all(w['original_pair_checks_pass'] for w in witnesses))


def signature(choice):return digest({k:choice['physical'][k] for k in ('center','band','pivots','parent')})


def variants(context,raw_parent):
    if raw_parent is None or raw_parent[1]-raw_parent[0]<6:return dict(seeds=[],arms={a:[] for a in ARMS})
    f=frame(context,raw_parent);base=[];memo={}
    def candidate(seed,small,recovered):
        key=int(seed),small,recovered
        if key not in memo:memo[key]=evaluate(f,int(seed),f['all_peaks'] if small else f['seeds'],recovered)
        return memo[key]
    for seed in f['seeds']:
        r=candidate(seed,False,False)
        if r is not None:base.append({**r,'is_original':True})
    arms={}
    for name,(recovered,small) in ARMS.items():
        results=deepcopy(base);seen={signature(v) for v in results}
        if recovered or small:
            for seed in f['seeds']:
                r=candidate(seed,small,recovered)
                if r is not None and signature(r) not in seen:results.append({**deepcopy(r),'is_original':False});seen.add(signature(r))
        arms[name]=results
    return dict(seeds=[dict(at=int(i+f['start']),center=float(f['sign']*f['rh'][i])) for i in f['seeds']],arms=arms)


def observation(context,parent,choices):
    if parent is None:
        facts=dict(value=None,reason='missing_raw_pre_candidate_parent');spans={};status='missing_evidence';chosen_key=None
    elif not choices:
        facts=dict(value=None,reason='no_completed_geometric_reaction_proposal',candidate_at=context.at,measurement_cutoff=parent[1]);spans=dict(parent=list(parent));status='missing_evidence';chosen_key=None
    else:
        sign=1 if context.side=='long' else -1;prior=context.dataset['bars'][context.at-40:context.at];unit=max(float(np.median([b['High']-b['Low'] for b in prior])),1e-8);selected=select_nearest([v['legacy'] for v in choices],sign*context.dataset['bars'][-1]['Close'],unit);chosen=next(v for v in choices if v['legacy'] is selected);price=float(sign*selected['center']);band=sorted(float(sign*x) for x in selected['band']);value=float((sign*context.dataset['bars'][-1]['Close']-selected['center'])/unit)
        facts=dict(value=value,selected_center=price,selected_band=band,selected_pivots=selected['pivots'],proposal_count=len(choices),candidate_at=context.at,measurement_cutoff=parent[1],prior40_unit=unit,selection='nearest_signed_close_in_unit_grid1e-9_then_latest_pivot_then_price',scope='Geometric price hypothesis only, no grade input or PT/DL certification; candidate candle may reach the object but cannot become a prior reaction.')
        spans=dict(parent=list(parent),normalization=[context.at-40,context.at-1]);status='measured';chosen_key=signature(chosen)
    return dict(at=context.at,side=context.side,status=status,context_key=context.key,facts=facts,spans=spans),chosen_key


def measure_from_parent_cache(context,raw_observation):
    if context.parent is not None or context.launch is not None or set(context.dataset)-MARKET_KEYS:raise ValueError('Closed market input without expected bounds required')
    if context.at<40 or len(context.dataset['bars'])!=context.at+1 or context.dataset['cutoff']!=context.dataset['bars'][-1]['time']:raise ValueError('Exactly closed prefix and40 prior bars required')
    r=raw_observation
    if set(r)-{'at','side','status','context_key','facts','spans'}:raise ValueError('Market-only raw parent cache required')
    if {'grade','grades','reference','target','targets','expected_clock','split','case_id'}.intersection(r['facts']):raise ValueError('Reference fields forbidden in raw parent cache')
    if (r['at'],r['side'],r['facts']['measurement_cutoff'])!=(context.at,context.side,context.at-1):raise ValueError('Raw parent cache coordinate mismatch')
    prior=Context.freeze(context.dataset,context.at-1,context.side)
    if digest(prior.dataset)!=r['facts']['input_sha']:raise ValueError('Raw parent belongs to another closed market')
    parent=r['spans']['parent']
    if parent is not None and (len(parent)!=2 or any(type(v) is not int for v in parent) or not 0<=parent[0]<=parent[1]<context.at):raise ValueError('Raw parent must precede candidate')
    result=variants(context,parent);out={}
    for arm,choices in result['arms'].items():
        observed,chosen=observation(context,parent,choices);out[arm]=dict(observation=observed,candidates=[dict(**v['physical'],history=v['history'],pair_witnesses=v['pair_witnesses'],proposed_pair_checks_all=v['proposed_pair_checks_all'],is_original=v['is_original'],object_signature=signature(v)) for v in choices],chosen_object_signature=chosen)
    return dict(input_sha=digest(context.dataset),context_key=context.key,raw_parent=parent,seed_pool=result['seeds'],arms=out,grade=None,eligibility_certified=False)
