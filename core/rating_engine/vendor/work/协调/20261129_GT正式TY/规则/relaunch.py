from math import isclose
from statistics import median

def point(result):
    return result['bar'],result['direction'],result['entry_sha']

READY={'S','A','B'}

ROUTE='回试仍守住原价带，按已通过资格的原结构评再次启动。'

def matching_clock(prior, observation):
    return (
        prior['grades']['dl']=='S'
        and prior['grades']['sf'] in ('1st','2nd')
        and all(prior['grades'][k] in READY for k in ('pt','lk'))
        and prior['grades']['ty'] in READY
        and observation['direction']==prior['direction']
        and observation['bar']>prior['bar']
        and observation['sf']=='2nd' and observation.get('reason')==ROUTE
    )

def check(worker,market,p,sf):
    from scripts.v3_benchmark.modular_v5.ty_candidates import frame,observation
    from scripts.v3_benchmark.modular_v5.sf import assess
    from scripts.v3_benchmark.modular_v5.ty import PriorOnlyTYHead
    from 未完成外沿试探的研究入口 import fixed
    deps,engine=worker.deps,worker.model.engine
    at,side,entry=point(p)
    old,spans,_,band=engine.observations(market,at,side)
    assert deps.digest(old.dataset)==entry
    original=spans['selected_structure']
    quote=band.facts.get('selected_band')
    replay=worker.second(market['bars'],p,quote,worker.path)
    if replay is None or replay['bar']!=sf['bar']:
        return None
    t=sf['bar']
    ctx,spans,_,_=engine.observations(market,t,side)
    assert deps.digest(ctx.dataset)==sf['entry_sha']
    native=worker.natural(market,t,side)
    proof=worker.shared(market,replay,original,spans['selected_structure'],native)
    if not proof or not proof['preserved']:
        return None
    stage=assess(ctx,prior_release_verified=True,parent_consumed=False).grade
    assert stage==sf['sf']=='2nd'
    ty=frame(ctx.dataset['bars'],side)
    q=observation(ty)
    a,b=q['span']
    launch=q['launch']
    # Re-test the adjustment between the first launch and the resumption.
    # A TY observed in the old pre-launch range does not belong to this move.
    if b-a+1<4 or not replay['retained_turn']<=a<=b<launch<=t or launch-replay['bar']!=0:
        return None
    # The independent observation reuses the earlier proven structure only
    # after the shared SF proof. The automatic primary path at t saw a
    # short new structure, and its PT/LK ratings are not portable.
    head=PriorOnlyTYHead(engine.bundle.TY_model)
    grade=str(head.predict([q['facts']])[0])
    grade=fixed.rate_closed_prefix(ctx.dataset['bars'],side,grade,selected_frame=ty)
    carried={k:p['grades'][k] for k in ('dl','pt','lk')}
    qualifications=deps.joint.gated({**carried,'sf':stage,'ty':grade,'dn':'待定'})
    assert {k:qualifications[k] for k in carried}==carried
    if qualifications['ty'] not in READY:
        return None
    return dict(observation=dict(bar=t,direction=side,entry_sha=sf['entry_sha'],launch=launch,
                span=[a,b],ty=qualifications['ty']),structure_proof=proof,qualified=qualifications,
                native_dl=native['grades']['dl'])
