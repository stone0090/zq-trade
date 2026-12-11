"""Grade-free event roles audit, then one fixed parent range-reach policy."""
import argparse
from copy import deepcopy
from collections import Counter,defaultdict
from dataclasses import asdict
from pathlib import Path
import numpy as np
from .audit import read,save
from .contracts import Context,ModuleResult,digest
from .clock_parent_span_benchmark import verify_sources
from .pt_price_event_roles import measure
from .research_runtime_v14 import load
from .clock_cohort_coverage import clock_layers
from .parent_shared_runtime import SharedParents,predict
from .lk_ab_market_retention import score
from v3_entry_events import measure_entry


def transformed(ctx,obj,a,b):
    ds=deepcopy(ctx.dataset)
    for bar in ds['bars']:
        o,h,l,c=[bar[k] for k in ('Open','High','Low','Close')]
        bar.update(Open=a*o+b,Close=a*c+b,High=max(a*h+b,a*l+b),Low=min(a*h+b,a*l+b))
    side=ctx.side if a>0 else ('short' if ctx.side=='long' else 'long')
    other=Context.freeze(ds,ctx.at,side);f=obj.facts
    facts=dict(selected_center=a*f['selected_center']+b,selected_band=sorted(a*p+b for p in f['selected_band']),unit=abs(a)*f['unit'],launch_hypothesis=f['launch_hypothesis'])
    return other,ModuleResult('pt',other.key,'transformed_object','measured',facts,obj.spans)


def run(study,source,out):
    dest=out/'PT压力对象事件角色';spec=read(dest/'spec.json');verify_sources(spec)
    ctl=read(out/'active_research_control.json');assert ctl['scores']==[62,330,135]
    market=read(source/'读图行情.json');profiles=read(study/'learned-events.json');meta=read(study/'manifest.json');cells=read(study/'full-visits-cells.json')
    base=read(Path(ctl['predictions']));points=read(Path(ctl['context_receipts']))['records'];inputs=read(out/'PT当前数值候选训练域2x2/runtime_inputs.json')
    original=out/'父窗启动实体门槛2x1';changed=read(original/'changed_module_measurements.json')['records'];observations={};checks=Counter();raw_deltas=[]
    stable_fields=('event_window','current_bar','range_reached_band','range_reached_center','current_close_beyond_band','last_pre_event_range_touch','last_pre_event_range_touch_age')
    def collect(key,ctx,obj):
        result=measure(ctx,obj);observations[key]=asdict(result)
        if result.status!='measured':checks['missing_'+str(result.facts['object_reason'])]+=1;return
        f=result.facts;checks['measured']+=1
        for label,a,b in [('affine',3.,100.),('mirror',-1.,2*max(bar['High'] for bar in ctx.dataset['bars'])+10.)]:
            other,trans=transformed(ctx,obj,a,b);g=measure(other,trans).facts
            for field in stable_fields:assert f[field]==g[field],(key,label,field)
            assert abs(f['band_floor_above_event_extreme_units']-g['band_floor_above_event_extreme_units'])<1e-8
            checks[label+'_stable_roles_exact']+=1
            for field in ('strict_legacy_body_cross_center','strict_legacy_range_reach_center'):
                if f[field]!=g[field]:raw_deltas.append(dict(key=key,transform=label,field=field,old=f[field],new=g[field]))
        if ctx.side=='long':
            start=f['launch_hypothesis'];rows=ctx.dataset['bars'];legacy=[i for i in range(start,ctx.at+1) if rows[i]['Open']<=f['selected_center']<rows[i]['Close']]
            assert legacy==f['strict_legacy_body_cross_center'];checks['old_literal_body_predicate_exact']+=1
    for key,p in points.items():
        n=key.split('/')[0];ctx=Context.freeze(market[n],p['at'],p['side']);cached=inputs[key];assert digest(ctx.dataset)==p['input_sha']==cached['input_sha']
        obj=ModuleResult('pt',cached['context_key'],'frozen_PT_market_numeric66',cached['status'],cached['facts'],cached['spans'])
        collect('main/'+key,ctx,obj)
    for key,p in changed.items():
        arm,n,clock=key.split('/');at=int(clock.split('_')[0]);side=clock.split('_')[1];ctx=Context.freeze(market[n],at,side)
        collect('phase59/'+key,ctx,ModuleResult(**p['PT_object']))
    save(dest/'event_role_receipts.json',dict(records=observations,checks=checks,raw_predicate_transform_deltas=raw_deltas,
        scope='Main241 and phase59 changed32 are distinct receipt cohorts, not273 independent GT cases. Stable event observations, not complete parent/selector metamorphic certification. Literal old predicates retain their numerical limitations.'))
    print('role checks',dict(checks),'literal transform deltas',len(raw_deltas),flush=True)
    # Body -> strict directional high reaching the same seed center; no other parent condition changes.
    decisions=read(original/'parent_decisions.json')['records'];range_decisions={};guard_stats=Counter()
    for key,r in decisions.items():
        row=deepcopy(r);body=r['body'];no_body=r['no_body'];chosen=body;fact=None
        trace=body['trace']
        if body['structure']!=no_body['structure']:
            ctx=Context.freeze(market[str(r['n'])],r['at'],r['side']);center=trace['wide_seed'];unit=trace['unit'];launch=len(ctx.dataset['bars'])-int(measure_entry(ctx.dataset['bars'],ctx.side)['proposal_bars'])
            obj=ModuleResult('pt',ctx.key,'wide_seed_candidate','measured',dict(selected_center=center,selected_band=[center-unit/2,center+unit/2],unit=unit,launch_hypothesis=launch),dict(parent=r['accepted']['main']))
            fact=asdict(measure(ctx,obj));reach=bool(fact['facts']['strict_legacy_range_reach_center']);body_cross=bool(fact['facts']['strict_legacy_body_cross_center'])
            assert not body_cross or reach
            chosen=no_body if reach else body;guard_stats.update(differing_old_parent_requests=1,seed_reached=reach,seed_unreached=not reach)
        row['range_reach']=deepcopy(chosen);row['range_reach']['event_role']=fact
        row['no_body']=deepcopy(chosen) # Explicit compatibility slot consumed by SharedParents, not an ablation label.
        row['compatibility_slot']='no_body slot carries range_reach choice; source phase59 raw decisions remain unchanged'
        range_decisions[key]=row
    save(dest/'sealed_range_parent_decisions.json',dict(records=range_decisions,stats=guard_stats,scope='One predicate: literal Open<=seed<Close -> directional maximum High>=same seed center. All three-test/search/cutoff/reselect/rear rules reused unchanged.'))
    print('range guards',dict(guard_stats),flush=True)
    names={p['profile'] for p in profiles.values()};bundles={name:load(study,name) for name in names};lookup={name:{} for name in names}
    for r in range_decisions.values():lookup[r['profile']][r['input_sha'],r['side']]=r
    shared={name:SharedParents(clock_layers(b.previous.previous)[-1].pt['selector'],lookup[name],'no_body') for name,b in bundles.items()}
    knownpoints=[('recipe14',points)]+[(arm,read(original/arm/'complete_context_receipts.json')['records']) for arm in ('body','no_body')]
    olddecisions=decisions
    def signature(n,policy):
        name=profiles[str(n)]['profile'];ds=market[str(n)];a=base[str(n)];requests={(a['bar'],a['direction']),(len(ds['bars'])-1,'long'),(len(ds['bars'])-1,'short')};result=[]
        for at,side in sorted(requests):
            ctx=Context.freeze(ds,at,side);key=f'{name}/{digest(ctx.dataset)}/{side}';r=range_decisions[key] if policy=='range_reach' else olddecisions[key]
            structure=r['accepted'] if policy=='accepted' else r[policy]['structure'];result.append([at,side,structure])
        return digest(result)
    knownpred={}
    for policy,ps in [('accepted',base)]+[(arm,read(original/arm/'automatic_predictions.json')) for arm in ('body','no_body')]:
        for m in meta:knownpred[str(m['n']),signature(m['n'],policy)]=(policy,ps[str(m['n'])])
    reviews={}
    for key,p in points.items():
        name=profiles[key.split('/')[0]]['profile'];r=lookup[name][p['input_sha'],p['side']];target=r['range_reach']['structure']
        same=next((origin,rs[key]) for origin,rs in knownpoints if (rs[key]['parent'],rs[key]['rear'])==(target['main'],target['rear']))
        reviews[key]={**same[1],'reused_from':same[0],'parent_policy':'range_reach'}
    save(dest/'context_receipts.json',dict(records=reviews,scope='Every point uses previously completed actual current14 assessment at the exact same market prefix and parent; no new given-context parent/grade supplied.'))
    path=dest/'partial_predictions.json';pred=read(path) if path.exists() else {};sentinel=any(p.get('unchanged_sentinel') for p in pred.values())
    for m in meta:
        n=str(m['n'])
        if n in pred:continue
        old=base[n];sig=signature(m['n'],'range_reach');same=knownpred.get((n,sig));check=same is not None and not sentinel;grades=reviews[f"{n}/{old['bar']}_{old['direction']}"]['grades']
        if same and not check:a={**same[1],'replayed':False,'reused_from':same[0]}
        else:
            actual=predict(dict(dataset=market[n],sha256=m['sha']),bundles[profiles[n]['profile']],shared[profiles[n]['profile']])
            assert (actual['bar'],actual['direction'],actual['entry_sha'],actual['grades'])==(old['bar'],old['direction'],old['entry_sha'],grades)
            if check:assert actual['research_horizon']==same[1]['group'];sentinel=True
            a=dict(bar=actual['bar'],direction=actual['direction'],entry_sha=actual['entry_sha'],grades=grades,group=actual['research_horizon'],replayed=True,unchanged_sentinel=check);print('range full',n,flush=True)
        assert a['grades']==grades;pred[n]=a;save(path,pred)
    save(dest/'automatic_predictions.json',pred);scores=score(meta,cells,base,pred);save(dest/'automatic_score.json',scores)
    body=read(original/'body/automatic_predictions.json');save(dest/'against_body_score.json',score(meta,cells,body,pred));given=defaultdict(Counter)
    for m in meta:
        hits=[reviews[f"{c['n']}/{c['at']}_{c['side']}"]['grades'][c['dim']]==c['reference'] for c in cells if c['n']==m['n']]
        for scope in ('all',m['split']):given[scope].update(cases=1,cells=len(hits),exact=all(hits),flat=sum(hits))
    save(dest/'given_context_score.json',dict(stats=given));verify_sources(spec);print('range score',scores['stats'],flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for name in ('study','source','out'):p.add_argument('--'+name,type=Path,required=True)
    run(**vars(p.parse_args()))
