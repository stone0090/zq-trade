"""LK body concentration relative to the PT-selected object in the same parent.

The tail windows are measurements, not certified shoulder/TY boundaries.
Unknown price context has an explicit availability flag, never an invented band.
"""
import numpy as np
from .contracts import digest
from .pt_pool import prepare_expanded,auto_band

FIELDS=('pt_context_present','tail8_distance','tail32_distance','tail8_near_fraction',
        'tail32_near_fraction','tail8_body_spread','tail32_body_spread')


def selected_band(dataset,at,side,parent,selector):
    if parent is None:return None
    pair=prepare_expanded(dataset,f'{at}_{side}',parent=parent,wick=True)
    if not pair:return None
    opts,unit=pair;rank=selector.predict([v['x'] for v in opts]);i=int(np.argsort(rank)[0]);winner=opts[i]
    end=min(parent[1],at-1);prior=auto_band(dataset['bars'][parent[0]:end+1]);half=float((prior[1]-prior[0])/2)
    return dict(band=[float(winner['center']-half),float(winner['center']+half)],center=float(winner['center']),
                coords=winner['coords'],source_parent=list(parent),source_end=end,candidates=len(opts))


def bind(observed,bars,side,price):
    if not observed:return None
    if price is None:
        extra={k:0. for k in FIELDS}
        return {**observed,'facts':{**observed['facts'],**extra},'price_band':None,'price_status':'missing_market_price_context'}
    start,end=observed['span'];rows=bars[start:end+1];sign=1 if side=='long' else -1
    band=price['band'] if side=='long' else [-price['band'][1],-price['band'][0]]
    if not band[0]<=band[1]:raise ValueError('Ordered PT band required')
    unit=max(float(np.median([r['High']-r['Low'] for r in rows[-64:]])),1e-8)
    body=sign*np.asarray([(r['Open']+r['Close'])/2 for r in rows]);extra={'pt_context_present':1.}
    for length in (8,32):
        tail=body[-length:];q=np.quantile(tail,[.2,.5,.8]);prefix='tail'+str(length)
        extra[prefix+'_distance']=float((band[0]-q[1])/unit)
        extra[prefix+'_near_fraction']=float(np.mean((tail>=band[0]-unit)&(tail<=band[1])))
        extra[prefix+'_body_spread']=float((q[2]-q[0])/unit)
    extra={k:extra[k] for k in FIELDS}
    return {**observed,'facts':{**observed['facts'],**extra},'price_band':price['band'],'price_status':'market_selected_same_parent',
            'price_hypothesis_sha':digest(dict(side=side,body_rows=rows,span=observed['span'],band=price['band']))}


def choose(head,prior,observed,old):
    """Missing PT context retains the frozen14 head, never zero-imputes a band."""
    from .lk_saved_candidate import pick
    if not observed:return old
    if observed['price_status']=='missing_market_price_context':
        original={**observed,'facts':{k:v for k,v in observed['facts'].items() if k not in FIELDS}}
        return pick(prior,original,old)
    return pick(head,observed,old)


def observe(ds,at,side,kernel,selector):
    from .contracts import Context
    from .lk_saved_candidate import bound_measure
    from .lk_posthead import enrich
    from core import teacher_v3_runtime as runtime
    ctx=Context.freeze(ds,at,side)
    parent=runtime.select_structure(dict(dataset=ctx.dataset,sha256=digest(ctx.dataset)),side)['main']
    ctx=Context.freeze(ds,at,side,parent)
    old=enrich(bound_measure(ctx,kernel),ctx.dataset['bars'],side)
    if not old:return None
    return bind(old,ctx.dataset['bars'],side,selected_band(ctx.dataset,at,side,parent,selector))


def candidate_scope(head,prior,kernel,selector):
    """Scoped research adapter; the market parent and PT choice remain automatic."""
    from contextlib import contextmanager
    from unittest.mock import patch
    from .lk_saved_candidate import FixedGrade
    import v5_joint_replay as joint
    @contextmanager
    def scope():
        original_features=joint.case_features;original_score=joint.score_entry
        def features(ds,at,side,keys):
            result=original_features(ds,at,side,keys)
            result['price_bound_LK_observation']=observe(ds,at,side,kernel,selector)
            return result
        def score(record,bundle,dl_override=None):
            old=original_score(record,bundle,dl_override)
            new=choose(head,prior,record['price_bound_LK_observation'],old['lk'])
            if new==old['lk']:return old
            updated={**bundle,'grades':{**bundle['grades'],'lk':FixedGrade(new)}}
            return original_score(record,updated,dl_override)
        with patch.object(joint,'case_features',features),patch.object(joint,'score_entry',score):yield
    return scope()
