from collections import Counter,defaultdict
from pathlib import Path
import json
import sys
from unittest.mock import patch
from contextlib import contextmanager,nullcontext
from threadpoolctl import threadpool_limits
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
BASE=ROOT/'DN单根收线留在已越障碍外的距离'
sys.path.insert(0,str(BASE))
from 复核实际动能调用及末根分组 import (STUDY,CUR,SF,src,read,predict,load,fit_old,prepare_training,
    PriceContours,research_runtime,joblib,digest,Context)
import 方向确认研究入口 as entry
import v5_joint_replay as joint

def save(path,d):
    if path.exists():
        assert read(path)==json.loads(json.dumps(d))
    else:
        tmp=path.with_suffix('.tmp')
        tmp.write_text(json.dumps(d,ensure_ascii=False,indent=2,allow_nan=False)+'\n')
        tmp.replace(path)

@contextmanager
def keep_at_review(n,clock,wanted,prior_grade):
    import pt_membership_runtime as membership
    original_predict=membership.outer_clock.predict
    calls=[]
    def evaluate(snapshot,bundle):
        original_review=membership.pt_return_retest.review
        def review(ds,at,side,grades,*args,**kwargs):
            revised,details=original_review(ds,at,side,grades,*args,**kwargs)
            assert [at,side,digest(Context.freeze(ds,at,side).dataset)]==clock
            assert grades['pt']==wanted and revised['pt']==prior_grade and wanted!=prior_grade
            calls.append(dict(input=grades.copy(),observed=revised.copy(),original_review=details))
            return grades.copy(),dict(old=wanted,new=wanted,
                diagnostic_retained_correct_initial_PT=True,original_review=details)
        with patch.object(membership.pt_return_retest,'review',review):
            return original_predict(snapshot,bundle)
    with patch.object(membership.outer_clock,'predict',evaluate):
        yield calls
    assert len(calls)==1,(n,calls)

def main(keep=False):
    first_file=HERE/'给定入口与两项初判的逐例实际下游.json'
    first={r['n']:r for r in read(first_file)['rows']} if keep else {}
    meta={m['n']:m for m in read(STUDY/'manifest.json')}
    manifest={str(n):v for n,v in meta.items()}
    source=ROOT/'公共入口_反向候选能否收复前一次启动'
    auto=read(source/'实体逆侧复核自动182例.json')
    fixed=ROOT/'公共入口_80例现行评级与漏选动作'
    prior=read(BASE/'已越价位自动182例.json')
    cs=defaultdict(dict)
    for c in read(STUDY/'full-visits-cells.json'):cs[c['n']][c['dim']]=c
    records=[]
    for original in read(fixed/'入口与六维必须分别解决的缺口.json')['rows']:
        n=original['n'];k=str(n);p=auto[k]
        clock=[p['bar'],p['direction'],p['entry_sha']]
        reachable='clock' in original
        if reachable:
            if clock!=original['clock']:
                p=read(fixed/f'现行入口条件运行_{n}.json') if original['status']=='given_selection' else prior[k]
            clock=p['clock'] if 'clock' in p else [p['bar'],p['direction'],p['entry_sha']]
            assert clock==original['clock'] and all(clock==[c['at'],c['side'],c['input_sha']] for c in cs[n].values())
        g=p['grades'];fix={d:cs[n][d]['reference'] for d in ('pt','lk') if reachable and g['dl']=='S' and d in cs[n] and g[d]!=cs[n][d]['reference']}
        records.append(dict(n=n,k=k,clock=clock,reachable=reachable,grades=g,group=p['group'],fix=fix))
    market=read(src/'读图行情.json');docs=read(ROOT/'当前定位覆盖与排序复核/sealed_market_choices.json')
    profiles=read(STUDY/'learned-events.json');coef=read(CUR/'源外系数与完整开发系数.json')['held_source']
    cofit=read(CUR/'来源隔离旧反应归属与整例.json')['models']
    val={m['cluster'] for m in meta.values() if m['split']=='validation'}
    rank=templates=None;models={};summary=defaultdict(Counter);rows=[]
    for r in records:
        n,k,clock,fix=r['n'],r['k'],r['clock'],r['fix']
        m=meta[n];fold=profiles[k]['profile'];at,side,sha=clock
        before=r['grades'];result=before;group=r['group'];trace=None
        recheck=keep and bool(first[n]['overwritten'])
        condition=HERE/(f'复核保留条件_{n}.json' if recheck else f'双项条件_{n}.json')
        previous=ROOT/f'80例按首个错项核对PT与LK真实门控/首错条件运行_{n}.json'
        provenance='沿用同入口自然输出'
        if keep and fix and not recheck:
            trace=dict(grades=first[n]['final'],group=first[n]['final_group'])
            provenance='复用第一项条件推理'
        if fix and not keep and len(fix)==1 and previous.exists():
            old=read(previous)
            if old['sha']==sha and old['before']==before and {old['dim']:old['truth']}==fix:
                trace=old
                provenance=str(previous.relative_to(ROOT))
        if fix and trace is None:
            provenance=condition.name
            if not condition.exists():
                if rank is None:
                    rank=fit_old(STUDY,market);templates=prepare_training()
                if fold not in models:
                    pt=research_runtime.load(STUDY,fold).pt
                    head=PriceContours(templates[fold],read(ROOT/f'LK市场父窗绑定实际价带/training_{fold}.json'),pt['selector'])
                    sf=read(SF/f'最高动作分_{fold}.json');sm=joblib.load(ROOT/f'入口显式候选方向/{fold}.joblib')
                    models[fold]=(load(STUDY,fold),head,sf,sm,pt['train_sources'])
                bundle,head,sf,sm,allowed=models[fold]
                for sources in (allowed,head.allowed,sf['allowed'],sm['train_clusters'],rank[fold][0],{meta[i]['cluster'] for i in cofit[m['cluster']]['train_cases']}):
                    assert m['cluster'] not in sources and not val.intersection(sources)
                ds=market[k];doc=docs[k];raw=read(ROOT/f'入口启动前原父窗长度/market_facts/{n:03}.json')
                assert digest(ds)==m['sha']==raw['market_sha']==doc['market_sha'] and raw['coords']==doc['coords']
                assert digest(Context.freeze(ds,at,side).dataset)==sha
                ix=next(i for i,c in enumerate(doc['coords']) if c[:2]==[at,side])
                cached=dict(sha=m['sha'],order=doc['order'],coords=doc['coords'],original16=raw['original16'])
                def choose(data,candidates,order,selector):
                    assert list(candidates[ix][:2])==[at,side]
                    return ix,dict(reason='given_clock_diagnostic')
                original_gate=joint.gated;calls=[]
                def gated(grades):
                    y=original_gate({**grades,**fix})
                    calls.append(dict(before=grades.copy(),after=y.copy()))
                    return y
                guard=keep_at_review(n,clock,fix['pt'],first[n]['final']['pt']) if recheck else nullcontext([])
                with guard as review_calls,patch.object(entry,'prior_choose',choose),patch.object(entry.direction,'direction',side_effect=lambda a,b,c:(c,[])),patch.object(joint,'gated',gated):
                    z=predict(dict(dataset=ds,sha256=m['sha']),bundle,coef[m['cluster']],sm['model'],head,rank[fold][1],sf,cached=cached)
                assert calls and [z['bar'],z['direction'],z['entry_sha']]==clock and z['source_sha']==m['sha']
                assert z['research_variant']=='v5_dn_close_beyond_crossed_obstacle'
                save(condition,dict(n=n,fold=fold,sha=sha,source_sha=m['sha'],clock=clock,fix=fix,before=before,calls=calls,
                                    grades=z['grades'],group=z['research_horizon'],pt_review=z['pt_review'],dn_stage=z['DN已越价位核验'],
                                    **({'review_calls':review_calls} if recheck else {})))
            trace=read(condition)
            assert trace['clock']==clock and trace['fix']==fix and trace['before']==before
        if trace:result=trace['grades'];group=trace['group']
        def wrong(grades,cl):
            return [d for d,c in cs[n].items() if cl!=[c['at'],c['side'],c['input_sha']] or grades[d]!=c['reference']]
        g0=auto[k];natural=wrong(before,clock)
        after=wrong(result,clock)
        # The earlier static calculation assigns both letters directly, even when DL has stopped.
        forced={d:c['reference'] for d,c in cs[n].items() if d in ('pt','lk') and r['reachable']}
        metrics=[('全自动',wrong(g0['grades'],[g0['bar'],g0['direction'],g0['entry_sha']]),g0['group']),
                 ('给入口',natural,r['group']),('静态两项',wrong({**before,**forced},clock),None),('初判干预',after,group)]
        for arm,errs,horizon in metrics:
            for scope in ['all',m['split']]:
                bucket=summary[arm+'/'+scope]
                bucket.update(n=1,exact=int(not errs),items=len(cs[n]),flat=len(cs[n])-len(errs))
                if horizon is not None:bucket['group']+=int(horizon==m['group'])
        rows.append(dict(**r,provenance=provenance,final=result,final_group=group,remaining=after,natural_wrong=natural,
                         overwritten=[d for d,v in fix.items() if result[d]!=v]))
    assert len(rows)==182 and sum(r['reachable'] for r in rows)==175
    assert summary['全自动/all']['exact']==82 and summary['给入口/all']['exact']==93 and summary['静态两项/all']['exact']==137
    if keep:assert all(not r['overwritten'] for r in rows)
    save(HERE/'保留正确PT后的实际下游.json' if keep else first_file,dict(counts=summary,rows=rows))
    print({k:dict(v) for k,v in summary.items()},flush=True)
if __name__=='__main__':
    with threadpool_limits(limits=1):main('--keep-reviewed' in sys.argv)
