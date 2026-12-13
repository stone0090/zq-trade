from pathlib import Path
from core.rating_engine.paths import vendor_source_relative
import sys
from unittest.mock import patch
from types import SimpleNamespace
import numpy as np
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
LK=ROOT/'LK相同正反模板的轮廓与回撤事实'
SF=ROOT/'SF用一级结构训练整窗内的最高动作分'
sys.path.insert(0,str(LK))
from 形态与数值同源正反对照 import Context,digest,read,measure,vote,get_module,select
from 同模板复核研究入口 import predict as prior_predict,PairedContours
from 价位对齐的轮廓比较 import shifted
from scripts.v3_benchmark.modular_v5.pt_market_input import PTMarketInput,raw_structure
from scripts.v3_benchmark.modular_v5.parent_anchor import propose
from v5_onset_rank import arrays,descriptors
from v5_release_stage_trial import features as sf_features
from scripts.v3_benchmark.modular_v5.lk_saved_candidate import FixedGrade
import v5_joint_replay as joint
from scipy.special import expit


class PriceContours:
    def __init__(self,training,price_templates,selector):
        self.rows,self.by_id,self.scales,self.groups,self.allowed=training
        self.selector=selector
        t={r['n']:r for r in price_templates}
        self.samples=[]
        for r in self.rows:
            z=t[r['n']]
            assert z['input_sha']==r['input_sha'] and vendor_source_relative(z['selector_path'])==vendor_source_relative(r['selector_path'])
            assert z['result']['spans']['body']==r['path_result']['spans']['measurement']
            center=z['result']['facts']['price_context']['selected_center']
            self.samples.append(shifted(r['path_result'],center,r['side']))
        self.samples=np.asarray(self.samples)
        self.method=get_module()
        self.fallback=PairedContours(training)

    def assess(self,ctx,obs):
        z=measure(ctx,obs)
        price=PTMarketInput().produce(ctx,self.selector).facts.get('selected_center')
        x=shifted(dict(status=z.status,facts=z.facts),price,ctx.side)
        if x is None:return self.fallback.assess(ctx,obs)
        pairs=[]
        if x is not None:
            _,cost=self.method.distances(x,self.samples)
            pairs=self.method.vote(cost,self.rows,self.groups)['source_votes']
        arms,detail=vote(obs,pairs,self.by_id,self.scales)
        # No market PT observation means no contour vote; original local grade remains available.
        return arms,detail


def sf_read(ctx,parent_model,head,selector):
    snap=dict(dataset=ctx.dataset,sha256=digest(ctx.dataset))
    raw=raw_structure(snap,ctx.side)
    pool=propose(ctx,raw)
    ranked=[]
    if ctx.side=='long' and pool:
        data=arrays(ctx.dataset['bars'],ctx.side)
        pr=parent_model.predict_proba([descriptors(data,*p) for p in pool])[:,1]
        for i in np.argsort(-pr,kind='stable'):
            a,b=pool[int(i)]
            if all(abs(a-l)>=5 for l,h in ranked):ranked.append([a,b])
            if len(ranked)==3:break
    runs=sf_features(ctx.dataset,ctx.at,ctx.side)
    assert runs['sha']==snap['sha256']
    stop=runs['launch']-1
    chosen=next(([a,min(b,stop)] for a,b in ranked if min(b,stop)-a+1>=90),None)
    if chosen is None:chosen=select(snap,ctx.side,raw,selector)[0]['main']
    l,h=chosen or (1,0);h=min(h,stop);opts=[v for v in runs['runs'] if l<=v[0]<=v[1]<=h]
    complete=max(0,runs['launch']-200)<=l<=h
    score=move=None
    if opts:
        x=(np.asarray([v[2] for v in opts])-head['mean'])/head['scale']
        probs=expit(x@head['beta'][:-1]+head['beta'][-1])
        i=int(probs.argmax());score=float(probs[i]);move=opts[i][:2]
    return dict(sha=snap['sha256'],ranked=ranked,window=chosen,move=move,highest=score,complete=complete,
                first=bool(complete and score is not None and score<=.5))


def predict(snapshot,bundle,coeff,side_model,contours,parent_model,sf_head,cached=None):
    old_features=joint.case_features;old_score=joint.score_entry
    measurements=[];decisions=[]
    def features(ds,at,side,keys):
        record=old_features(ds,at,side,keys)
        ctx=Context.freeze(ds,at,side)
        result=sf_read(ctx,parent_model,sf_head,contours.selector)
        assert record['sha']==result['sha']
        measurements.append(result)
        return {**record,'sf_scope_market':result}
    def score(record,heads,dl_override=None):
        g=old_score(record,heads,dl_override)
        if record['sf_scope_market']['first'] and g['sf']=='2nd':
            altered={**heads,'grades':{**heads['grades'],'sf':FixedGrade('1st')}}
            out=old_score(record,altered,dl_override)
            decisions.append([g['sf'],out['sf']])
            return out
        return g
    with patch.object(joint,'case_features',features),patch.object(joint,'score_entry',score):
        result=prior_predict(snapshot,bundle,coeff,side_model,contours,cached=cached)
    assert len(measurements)==1 and measurements[0]['sha']==result['entry_sha']
    return {**result,'SF_scope_evidence':measurements[0],'SF_scope_calls':decisions,
            'research_variant':'v5_price_aligned_lk_and_bounded_sf'}
