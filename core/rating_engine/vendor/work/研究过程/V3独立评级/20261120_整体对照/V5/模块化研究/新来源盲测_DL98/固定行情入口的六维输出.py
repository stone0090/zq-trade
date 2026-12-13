from contextlib import ExitStack
from functools import lru_cache
from 原始行情推理 import *
from 核重复起算新收线的全链实际分级 import joint
from 核短窗起点的两次收盘与来路交易区间 import frame,fit,estimate,cutoffs,fit_matched,check
from 从四个机器窗估算整理根数区间 import NAMES
from 固定候选至95阶段的入口与DL import rate_dl as rate171
import v5_boundary_replay as boundary


def prepare_starts(ids,meta,market):
    reg={r['n']:r for r in read(ROOT/'DL整理数到启动前还是评估收线/冻结父窗右端与源外选择.json')['rows']}
    ids=tuple(i for i in ids if i in reg)
    if not set(ids)<={m['n'] for m in meta}:raise ValueError('Training outside development split')
    file=MODELS/f'短窗起点_{digest(list(ids))}.joblib'
    if file.exists():return joblib.load(file)
    windows={};mats={}
    for j in ids:
        r=reg[j];a,b=r['left'],r['end'];side=r['given']['side']
        windows[j]=a,b,side
        for e in cutoffs(a,b,True):mats[j,e]=frame(market[str(j)]['bars'],side,e)
    heads=fit(ids,mats,windows,False),fit(ids,mats,windows,True),fit_matched(ids,windows,mats)[0]
    joblib.dump(heads,file);return heads


def early_witness(ctx,before,later):
    if not(before['veto'] and not later['apply'] and before.get('tested',{}).get('right')):return False
    q=before['observation']['query'];cut=before['observation']['both_endpoints']['start']
    b=ctx.dataset['bars'];s=ctx.side;sg=1 if s=='long' else -1;prices=before['band'];edge=max(sg*x for x in prices)
    for e in visits(b,prices,before['end'],s):
        if e['role']!='test' or not q-89<=e['last']<q or not e['confirmed']<cut or e['confirmed']>q:continue
        if any(sg*r['Close']>edge for r in b[e['confirmed']:q+1]):continue
        hold=origin_hold(b,prices,s,e,q)
        if hold and hold['close'] is None:return True
    return False


def predict_at(engine,ds,menu,point,short_heads,observations,versions):
    t,s=point;ctx,spans,counts,band=observations(t,s)
    quotes=band.facts.get('selected_band');later=market_veto(ctx,spans,counts,quotes,engine.volume,'成交量')
    before=trip_module.assess(ctx,band)
    veto=(before['veto'] and not early_witness(ctx,before,later)) or later['apply']
    coords=list(menu['coords']);x=list(menu['original16']);order=list(menu['order'])
    idx=next((i for i,c in enumerate(coords) if tuple(c[:2])==point),None)
    if idx is None:
        idx=len(coords);coord,vector=describe(ds,t,s);coords.append(coord);x.append(vector);order.append(idx)
    cache=dict(sha=menu['sha'],coords=coords,original16=x,order=order)
    def fixed(data,candidates,ranking,selector):
        if tuple(candidates[idx][:2])!=point:raise ValueError('Point differs from selected clock')
        return idx,dict(reason='frozen_market_clock')
    def apply(*,wanted=None,ty=None):
        old_gate=joint.gated;orig=trip_module.assess
        def gate(g):
            values=g.copy()
            if wanted is not None:values['dl']=wanted
            if ty is not None and values['ty']=='A':values['ty']=ty
            return old_gate(values)
        def market(context,obs):
            if digest(context.dataset)!=digest(ctx.dataset):raise ValueError('Unexpected prefix')
            return dict(orig(context,obs),veto=veto if wanted!='S' else False)
        with ExitStack() as st:
            st.enter_context(patch.object(entry,'prior_choose',fixed))
            st.enter_context(patch.object(entry.direction,'direction',side_effect=lambda a,b,c:(c,[])))
            st.enter_context(patch.object(trip_module,'assess',market))
            if wanted is not None or ty is not None:st.enter_context(patch.object(joint,'gated',gate))
            if wanted=='S':st.enter_context(patch.object(boundary,'at_boundary',return_value=None))
            r=engine.natural(ds,cache)
        assert (r['bar'],r['direction'])==point and r['entry_sha']==digest(ctx.dataset)
        return dict(bar=t,direction=s,entry_sha=r['entry_sha'],grades=r['grades'],group=r['research_horizon'])
    raw=apply();before_dl=raw['grades']['dl'];grade=before_dl;bars=ctx.dataset['bars'];end=later['end']
    if grade=='S' and all(spans.get(name) and spans[name][1]-spans[name][0]+1>=90 for name in NAMES):
        features=frame(bars,s,end);med=[estimate(h,features)['median'] for h in short_heads()]
        if len(set(med))==1 and check(bars,end,med[0]).get('body',{}).get('apart'):grade='C'
    grade=rate_dl_with_quotes(ctx.dataset,s,grade,spans,quotes)
    output={}
    for version in versions:
        target=grade if version=='162' else rate171(ctx.dataset,s,grade)
        result=raw if target==before_dl else apply(wanted=target)
        ty=rate_closed_prefix(bars,s,result['grades']['ty'])
        if ty!=result['grades']['ty']:result=apply(wanted=target if target!=before_dl else None,ty=ty)
        assert result['grades']['dl']==target
        term=assess(ds,result,spans['selected_structure'],end)
        output[version]=dict(result,group='近2周有机会' if term.get('middle') else result['group'])
    return output
