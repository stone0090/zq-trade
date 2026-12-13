from collections import defaultdict
from functools import lru_cache
from contextlib import ExitStack
from types import SimpleNamespace
from unittest.mock import patch
import numpy as np
from 核末根未过九十根外沿的真实下游 import (HERE,ROOT,STUDY,DL,CUR,SF,read,save,score,Context,digest,market_veto,
    assess,rate_closed_prefix,fit_old,prepare_training,research_runtime,PriceContours,joblib,predict,load,entry,joint,threadpool_limits)
import 同侧退回研究入口 as trip_module
from 逐次确认 import visits
from 左试价来路低点与第九十根归属 import origin_hold


def describe(ds,t,side):
    bars=ds['bars'];sign=1 if side=='long' else -1
    o,h,l,c=(np.asarray([b[k] for b in bars]) for k in ('Open','High','Low','Close'));last=len(c)-1
    scale=max(float(np.median(h[t-40:t]-l[t-40:t])),1e-8)
    top,bottom=np.quantile(h[t-90:t],.9),np.quantile(l[t-90:t],.1)
    edge=float(top if sign==1 else bottom);width=max(float(top-bottom),scale)
    recent=sign*(c[t:min(last,t+3)+1]-c[t])/scale
    x=[last-t,t==last,sign*(c[t]-o[t])/scale,sign*(c[t]-c[t-1])/scale,sign*(o[t]-c[t-1])/scale,
       (h[t]-l[t])/scale,sign*(c[t]-edge)/width,sign*(c[t-1]-edge)/width,sign*(c[t-1]-c[t-4])/scale,
       sign*(c[t-1]-c[t-12])/scale,sign*(c[t]-c[t-3])/scale,sign*(c[last]-c[t])/width,
       max(recent),min(recent),(max(h[t-4:t])-min(l[t-4:t]))/width,width/scale]
    return [t,side,edge,width],np.asarray(x,dtype=float).tolist()


def run(base_name='早试价守住来路的完整180例.json', picks_name='多头首名一致与三根重复起算的市场选择.json',
        choice_field='picks', arm='first', receipt_prefix='重复起算去重后自然分级', reason='first_start_of_same_three_bar_deadline',
        full_name='同次突破重复起算去重的完整180例.json', score_name='同次突破重复起算去重的全链得失.json',
        check_extra_gate=None, release_from_quotes=None):
    ms=read(HERE/'正式180例清单.json');base=read(HERE/base_name)
    choices=read(HERE/picks_name);ds_all=read(STUDY.parents[1]/'GT独立判图/20261120_全库复判/读图行情.json')
    windows=read(ROOT/'DL直接启动量与旧评级依赖/context_measurements.json');bands=read(ROOT/'DL同价带跨九十根证据/market_facts.json')
    folds=read(STUDY/'learned-events.json');models=read(DL/'按冻结来源的交易日判读系数.json');docs=read(ROOT/'当前定位覆盖与排序复核/sealed_market_choices.json')
    coef=read(CUR/'源外系数与完整开发系数.json')['held_source'];cells=defaultdict(dict)
    for c in read(STUDY/'full-visits-cells.json'):cells[c['n']][c['dim']]=c
    @lru_cache(None)
    def material():return fit_old(STUDY,ds_all),prepare_training()
    out=base.copy();traces={}
    for m in ms:
        n=m['n'];k=str(n);p=base[k];v=choices[k];cl=v[choice_field][arm];t,s,sha=cl;ds=ds_all[k]
        assert digest(ds)==m['sha'] and v['old']==[p['bar'],p['direction'],p['entry_sha']]
        if cl==v['old']:continue
        ctx=Context.freeze(ds,t,s);key=f'{k}/{t}_{s}';f=folds[k]['profile'];w=windows[key]['roles'];band=bands[key]
        assert digest(ctx.dataset)==sha==windows[key]['input_sha']==band['input_sha']
        if check_extra_gate is not None:check_extra_gate(ctx,w['spans'],cl)
        later=market_veto(ctx,w['spans'],w['facts']['counts'],band['facts'].get('selected_band'),models[f]['成交量'],'成交量')
        before=trip_module.assess(ctx,SimpleNamespace(**band));test_data=[]
        if before['veto'] and not later['apply'] and before.get('tested',{}).get('right'):
            q=before['observation']['query'];cut=before['observation']['both_endpoints']['start'];b=ctx.dataset['bars'];sign=1 if s=='long' else -1
            prices=before['band'];far=max(sign*x for x in prices)
            for e in visits(b,prices,before['end'],s):
                if e['role']!='test' or not q-89<=e['last']<q or not e['confirmed']<cut or e['confirmed']>q:continue
                if any(sign*r['Close']>far for r in b[e['confirmed']:q+1]):continue
                hold=origin_hold(b,prices,s,e,q)
                if hold and hold['close'] is None:test_data.append(dict(start=e['start'],origin=hold))
        release=bool(release_from_quotes and release_from_quotes(ctx,w['spans'],band['facts'].get('selected_band')))
        d=docs[k];bank=read(ROOT/f'入口启动前原父窗长度/market_facts/{n:03}.json')
        assert d['coords']==bank['coords'] and d['market_sha']==bank['market_sha']==m['sha']
        coords=d['coords'].copy();mat=bank['original16'].copy();order=d['order'].copy()
        for c0,x0 in zip(coords,mat,strict=True):
            coord,x=describe(ds,*c0[:2]);np.testing.assert_array_equal(x,x0);assert coord==c0
        idx=next((i for i,c in enumerate(coords) if c[:2]==cl[:2]),None)
        added=idx is None
        if added:
            coord,x=describe(ds,t,s);idx=len(coords);coords.append(coord);mat.append(x);order.append(idx)
        cache=dict(sha=m['sha'],coords=coords,order=order,original16=mat)
        def actual(ty=None):
            ranks,templates=material();pt=research_runtime.load(STUDY,f).pt
            head=PriceContours(templates[f],read(ROOT/f'LK市场父窗绑定实际价带/training_{f}.json'),pt['selector'])
            sf=read(SF/f'最高动作分_{f}.json');sm=joblib.load(ROOT/f'入口显式候选方向/{f}.joblib')
            excluded={a['cluster'] for a in ms if a['split']=='validation'}|{m['cluster']}
            assert all(not excluded.intersection(ids) for ids in (ranks[f][0],pt['train_sources'],sm['train_clusters'],head.allowed,sf['allowed']))
            def choose(data,candidates,ranking,selector):
                assert candidates[idx][:2]==cl[:2]
                return idx,dict(reason=reason)
            orig=trip_module.assess;gate=joint.gated;calls=[]
            def same(context,obs):
                z=orig(context,obs)
                assert digest(context.dataset)==sha and before['veto']==z['veto']
                calls.append(z['veto'])
                return {**z,'veto':not release and ((z['veto'] and not test_data) or later['apply'])}
            def adjust(g):
                g=g.copy()
                if release:g['dl']='S'
                if ty is not None and g['ty']=='A':g['ty']=ty
                return gate(g)
            with ExitStack() as stack:
                stack.enter_context(patch.object(entry,'prior_choose',choose))
                stack.enter_context(patch.object(entry.direction,'direction',side_effect=lambda a,b,c:(c,[])))
                stack.enter_context(patch.object(trip_module,'assess',same))
                if ty is not None or release:stack.enter_context(patch.object(joint,'gated',adjust))
                r=predict(dict(dataset=ds,sha256=m['sha']),load(STUDY,f),coef[m['cluster']],sm['model'],head,ranks[f][1],sf,cached=cache)
            assert calls and [r['bar'],r['direction'],r['entry_sha']]==cl and r['source_sha']==m['sha']
            return dict(grades=r['grades'],group=r['research_horizon'],calls=calls,dn=r['DN已越价位核验'])
        path=f'{receipt_prefix}_{n:03}.json'
        if not (HERE/path).exists():
            raw=actual();new_ty=rate_closed_prefix(ctx.dataset['bars'],s,raw['grades']['ty'])
            checked=raw if new_ty==raw['grades']['ty'] else actual(new_ty)
            assert checked['grades']['ty']==new_ty and (not release or checked['grades']['dl']=='S')
            save(path,dict(clock=cl,source_sha=m['sha'],added=added,witness=test_data,later=later,raw=raw,checked=checked))
        z=read(HERE/path);assert z['source_sha']==m['sha'] and z['clock']==cl and z['witness']==test_data
        r=z['checked'];new=dict(bar=t,direction=s,entry_sha=sha,grades=r['grades'],group=r['group'])
        term=assess(ds,new,w['spans']['selected_structure'],later['end'])
        if term.get('middle'):new['group']='近2周有机会'
        out[k]=new;traces[k]=dict(clock=cl,terminal=term,receipt=path)
    save(full_name,out)
    bef,_,a=score(ms,base,cells);aft,groups,b=score(ms,out,cells)
    diff={f:[dict(n=n,delta=b[n][f]-v[f]) for n,v in a.items() if b[n][f]!=v[f]] for f in ('dl','whole','flat','group')}
    save(score_name,dict(before=bef,after=aft,groups=groups,changes=diff,traces=traces))
    print({k:dict(v) for k,v in aft.items()});print(diff)
if __name__=='__main__':
    with threadpool_limits(limits=1):run()
