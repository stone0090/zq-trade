from collections import defaultdict
from functools import lru_cache
from unittest.mock import patch
import sys
from threadpoolctl import threadpool_limits
from 累计推进父窗确认的真实下游 import score
from 核对换选后的真实下游 import DL,Context,HERE,ROOT,STUDY,assess,digest,market_veto,rate_closed_prefix,read,save
sys.path.insert(0,str(ROOT/'正确入口下同时校正PT与LK初判的真实可达性'))
from 正确入口的双项条件运行 import CUR,SF,predict,load,fit_old,prepare_training,PriceContours,research_runtime,joblib,entry,joint


def run():
    meta=read(HERE/'正式180例清单.json'); base=read(HERE/'累计推进与跳空接力的完整180例.json')
    picks=read(HERE/'末根同段继续与启动前外沿的市场输出.json')
    market=read(STUDY.parents[1]/'GT独立判图/20261120_全库复判/读图行情.json')
    ws=read(ROOT/'DL直接启动量与旧评级依赖/context_measurements.json');bands=read(ROOT/'DL同价带跨九十根证据/market_facts.json')
    models=read(DL/'按冻结来源的交易日判读系数.json');folds=read(STUDY/'learned-events.json')
    pool={r['n']:r for r in read(ROOT/'PT与LK分别修正及联合修正的实际收益/两个入口口径的真实四臂.json')['rows']}
    docs=read(ROOT/'当前定位覆盖与排序复核/sealed_market_choices.json')
    cells=defaultdict(dict)
    for c in read(STUDY/'full-visits-cells.json'):cells[c['n']][c['dim']]=c
    @lru_cache(None)
    def materials():
        return fit_old(STUDY,market),prepare_training()
    out={};traces={}
    for m in meta:
        n=m['n'];k=str(n);p=base[k];z=picks[k];cl=z['picks']['fixed90'];t,s,sha=cl;ds=market[k];ctx=Context.freeze(ds,t,s)
        assert digest(ds)==m['sha'] and digest(ctx.dataset)==sha and z['old']==[p['bar'],p['direction'],p['entry_sha']]
        if cl==z['old']:out[k]=p;continue
        key=f'{n}/{t}_{s}';w=ws[key]['roles'];f=folds[k]['profile']
        assert pool[n]['clock']==cl and ws[key]['input_sha']==bands[key]['input_sha']==sha
        prior=pool[n]['arms']['给可达入口']['无干预'];g=prior['grades'].copy();group=prior['group']
        veto=market_veto(ctx,w['spans'],w['facts']['counts'],bands[key]['facts'].get('selected_band'),models[f]['成交量'],'成交量')
        dl='C' if veto['apply'] else g['dl']
        ty=rate_closed_prefix(ctx.dataset['bars'],s,g['ty']) if dl=='S' else '不适用'
        calls=[]
        if dl!=g['dl'] or ty!=g['ty']:
            fname=f'末根同钟市场否决后真实执行_{n:03}.json'
            if not (HERE/fname).exists():
                rank,templates=materials();pt=research_runtime.load(STUDY,f).pt
                head=PriceContours(templates[f],read(ROOT/f'LK市场父窗绑定实际价带/training_{f}.json'),pt['selector'])
                sf=read(SF/f'最高动作分_{f}.json');sm=joblib.load(ROOT/f'入口显式候选方向/{f}.joblib')
                excluded={v['cluster'] for v in meta if v['split']=='validation'}|{m['cluster']}
                assert all(not excluded.intersection(ids) for ids in (pt['train_sources'],head.allowed,sf['allowed'],sm['train_clusters'],rank[f][0]))
                coef=read(CUR/'源外系数与完整开发系数.json')['held_source'][m['cluster']]
                d=docs[k];bank=read(ROOT/f'入口启动前原父窗长度/market_facts/{n:03}.json')
                assert bank['market_sha']==d['market_sha']==m['sha'] and bank['coords']==d['coords']
                ix=next(i for i,c in enumerate(d['coords']) if c[:2]==cl[:2])
                cached=dict(sha=m['sha'],order=d['order'],coords=d['coords'],original16=bank['original16'])
                gate=joint.gated
                def choose(data,candidates,order,selector):
                    assert list(candidates[ix][:2])==cl[:2]
                    return ix,dict(reason='market_selected_unfinished_terminal_launch')
                def apply(grades):
                    adjusted=grades.copy()
                    if veto['apply']:adjusted['dl']='C'
                    if ty!=g['ty'] and adjusted['dl']=='S' and adjusted['ty']==g['ty']:adjusted['ty']=ty
                    after=gate(adjusted);calls.append(dict(before=grades.copy(),after=after.copy()))
                    return after
                with patch.object(entry,'prior_choose',choose),patch.object(entry.direction,'direction',side_effect=lambda a,b,c:(c,[])),patch.object(joint,'gated',apply):
                    res=predict(dict(dataset=ds,sha256=m['sha']),load(STUDY,f),coef,sm['model'],head,rank[f][1],sf,cached=cached)
                assert calls and [res['bar'],res['direction'],res['entry_sha']]==cl and res['source_sha']==m['sha']
                save(fname,dict(clock=cl,market_sha=m['sha'],input_grades=g,veto=veto,expected_ty=ty,calls=calls,
                                grades=res['grades'],group=res['research_horizon'],dn=res['DN已越价位核验']))
            rec=read(HERE/fname);assert rec['clock']==cl and rec['market_sha']==m['sha'] and rec['input_grades']==g and rec['veto']==veto and rec['expected_ty']==ty
            g=rec['grades'];group=rec['group'];calls=rec['calls']
        assert g['dl']==dl and g['ty']==ty
        if dl=='C':assert all(v=='不适用' for d,v in g.items() if d!='dl')
        new=dict(bar=t,direction=s,entry_sha=sha,grades=g,group=group)
        terminal=assess(ds,new,w['spans']['selected_structure'],veto['end'])
        if terminal.get('middle'):new['group']='近2周有机会'
        out[k]=new;traces[k]=dict(clock=cl,market_sha=m['sha'],veto=veto,ty=ty,terminal=terminal,
                                   model_calls=len(calls),grades=g,incorrect=[d for d,c in cells[n].items() if cl!=[c['at'],c['side'],c['input_sha']] or g[d]!=c['reference']])
    save('末根未过九十根外沿的完整180例.json',out)
    bef,_,a=score(meta,base,cells);aft,groups,b=score(meta,out,cells)
    changes={field:[dict(n=n,delta=b[n][field]-old[field]) for n,old in a.items() if b[n][field]!=old[field]] for field in ('dl','whole','flat','group')}
    assert bef['all']['dl']==140 and aft['all']['dl']==143 and set(traces)=={'25','50','78'}
    save('末根未过九十根外沿的全链得失与回执.json',dict(before=bef,after=aft,groups=groups,changes=changes,traces=traces))
    print({k:dict(v) for k,v in aft.items()});print(changes)
if __name__=='__main__':
    with threadpool_limits(limits=1):run()
