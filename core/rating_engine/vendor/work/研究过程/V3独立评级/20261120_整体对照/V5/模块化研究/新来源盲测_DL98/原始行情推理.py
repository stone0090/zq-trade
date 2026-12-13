"""Reconstruct the original market-only modules for an unseen frozen chart."""
from functools import lru_cache
from pathlib import Path
import sys
import numpy as np
from 研究范围 import OUT,H,MARKET,STUDY,scope
sys.path.insert(0,str(H))
from 核重复起算新收线的全链实际分级 import (ROOT,DL,CUR,SF,read,Context,digest,joblib,predict,load,fit_old,
    prepare_training,research_runtime,PriceContours,entry,threadpool_limits,trip_module,origin_hold,visits,
    market_veto,assess,rate_closed_prefix,describe)
from scripts.v3_benchmark.modular_v5 import clock_measured_gate as clock_gate
from scripts.v3_benchmark.modular_v5.clock_cohort_coverage import clock_layers
from scripts.v3_benchmark.modular_v5.pt_market_input import raw_structure,extend_parent
from scripts.v3_benchmark.modular_v5.dl_context_roles import measure as count_roles
from scripts.v3_benchmark.modular_v5.dl_same_band_bridge import produce as band_roles
from scripts.v3_benchmark.modular_v5.facts import plain
from scripts.v3_benchmark.modular_v5.research_runtime_v3 import context_scope
from scripts.v3_benchmark.v3_entry_events import measure_entry
from 从150版接续的行情选点与DL模块 import rate_dl_with_quotes
from unittest.mock import patch
import 同一入口的联合研究推理 as joint_stage

MODELS=OUT/'冻结的旧训练参数'


def prepare():
    rows=scope('development');allowed={m['cluster'] for m in rows}
    MODELS.mkdir(exist_ok=True)
    file=MODELS/'父窗和轮廓.joblib'
    if not file.exists():
        data=read(MARKET);rank=fit_old(STUDY,data);templates=prepare_training()
        assert set(rank['development'][0]) <= allowed and set(templates['development'][-1]) <= allowed
        joblib.dump((rank,templates),file)
    return file


@lru_cache(None)
def saved():
    return joblib.load(MODELS/'父窗和轮廓.joblib')


class OldMarket:
    def __init__(self,fold='development',source=None):
        self.fold=fold;rank,templates=saved()
        self.bundle=load(STUDY,fold)
        self.b10=clock_layers(self.bundle.previous.previous)[1]
        self.original=joblib.load(STUDY/f'V5/连续性核验/前置修正组合回放/{fold}.joblib')['locator']
        self.pt=research_runtime.load(STUDY,fold).pt['selector']
        self.contours=PriceContours(templates[fold],read(ROOT/f'LK市场父窗绑定实际价带/training_{fold}.json'),self.pt)
        self.parent_model=rank[fold][1]
        self.sf=read(SF/f'最高动作分_{fold}.json')
        self.side=joblib.load(ROOT/f'入口显式候选方向/{fold}.joblib')['model']
        coeff=read(CUR/'源外系数与完整开发系数.json')
        self.coef=coeff['development_only'] if source is None else coeff['held_source'][source]
        self.volume=read(DL/'按冻结来源的交易日判读系数.json')[fold]['成交量']

    def menu(self,ds):
        coords,X=clock_gate.proposals(ds);Z=clock_gate.enrich(ds,coords,X)
        old=self.original.predict_proba(X);new=self.b10.clock_head.predict_proba(Z)
        gate=clock_gate.choose(old,new,Z[:,-1]);prob=(new if gate['apply_augmented'] else old)[:,1]
        order=np.argsort(-prob,kind='stable').tolist()
        return dict(sha=digest(ds),coords=[list(c) for c in coords],original16=np.asarray(X).tolist(),
                    order=order,selected=list(coords[order[0]][:2]),gate=gate,probabilities=prob.tolist())

    def natural(self,ds,menu):
        return predict(dict(dataset=ds,sha256=digest(ds)),self.bundle,self.coef,self.side,
                       self.contours,self.parent_model,self.sf,cached=menu)

    def observations(self,ds,at,side):
        ctx=Context.freeze(ds,at,side)
        snap=dict(dataset=ctx.dataset,sha256=digest(ctx.dataset))
        parent=extend_parent(snap,side,raw_structure(snap,side),self.pt)[0]['main']
        roles=count_roles(Context.freeze(ds,at,side,parent))
        with context_scope(clock_layers(self.bundle.previous.previous)[-1]):
            band=band_roles(ctx,self.pt)
        return ctx,plain(roles.spans),plain(roles.facts['counts']),band


def demo():
    m=scope('regression')[0];k=str(m['n']);ds=read(MARKET)[k];f=read(STUDY/'learned-events.json')[k]['profile']
    prepare()
    eng=OldMarket(f,m['cluster']);menu=eng.menu(ds)
    expected=read(ROOT/'当前定位覆盖与排序复核/sealed_market_choices.json')[k]
    for key in ('coords','selected','order','gate'):assert menu[key]==expected[key],key
    result=eng.natural(ds,menu);p=read(ROOT/'DN单根收线留在已越障碍外的距离/已越价位自动182例.json')[k]
    assert (result['bar'],result['direction'],result['grades'],result['research_horizon'])==(p['bar'],p['direction'],p['grades'],p['group'])
    ctx,spans,counts,band=eng.observations(ds,p['bar'],p['direction'])
    key=f"{k}/{p['bar']}_{p['direction']}"
    assert spans==read(ROOT/'DL直接启动量与旧评级依赖/context_measurements.json')[key]['roles']['spans']
    assert plain(band.facts)==read(ROOT/'DL同价带跨九十根证据/market_facts.json')[key]['facts']
    print('cold legacy menu, six natural grades, group, and measurements match',k)

if __name__=='__main__':
    with threadpool_limits(limits=1):demo()
