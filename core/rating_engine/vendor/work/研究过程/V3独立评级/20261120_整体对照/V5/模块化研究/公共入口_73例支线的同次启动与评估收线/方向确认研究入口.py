from pathlib import Path
from unittest.mock import patch
import sys
import numpy as np
from 同根方向及越界确认 import last_break,load_module,root
from 同侧退回研究入口 import predict as previous_predict
import clock_return_runtime as clock
import v5_joint_replay as joint
from scripts.v3_benchmark.modular_v5.contracts import digest

outer=clock.previous.outer_clock
direction=load_module(root/'公共入口_固定所选收线比较双向/同根方向.py')
prior_choose=clock.choose

def predict(snapshot,bundle,coefficients,side_model,*,cached=None):
    ds=snapshot['dataset']
    if cached is None:
        coords,x=outer.clocks.proposals(ds)
    else:
        assert cached['sha']==snapshot['sha256']==digest(ds)
        coords,x=cached['coords'],np.array(cached['original16'])
    def choose(data,candidates,order,selector):
        first,detail=prior_choose(data,candidates,order,selector)
        at,side=candidates[first][:2]
        assert list(map(list,candidates))==list(map(list,coords))
        available=[i for i,c in enumerate(candidates) if c[0]==at]
        if not any(candidates[i][1]!=side for i in available):return first,detail
        pp,*_=direction.sym.symmetric(side_model,np.asarray(x)[available])
        proposal,probabilities=direction.direction([candidates[i] for i in available],pp,[at,side])
        k,physical=last_break(data['bars'],at)
        new=next(i for i in available if list(candidates[i][:2])==proposal) if proposal[1]==physical else first
        return new,{**detail,'direction_confirmation':dict(before=[at,side],model=proposal,probabilities=probabilities,
                           confirmed_at=k,price_direction=physical,after=list(candidates[new][:2]))}
    def from_cache(snapshot,bundle,head):
        base=bundle.previous.previous.previous.previous
        chosen,trace=outer.choose(ds,coords,cached['order'],base.pt['selector'])
        selected=np.zeros((len(coords),2));selected[:,0]=1;selected[chosen]=[0,1]
        result=outer.clocks.previous_predict(snapshot,outer.clocks.install_clock(bundle,x,selected))
        assert [result['bar'],result['direction']]==list(coords[chosen][:2])
        return {**result,'outer_clock':trace}
    runner=from_cache if cached is not None else outer.market_predict
    with patch.object(clock,'choose',choose), patch.object(outer,'market_predict',runner),patch.object(joint,'proposals',return_value=(coords,x)):
        result=previous_predict(snapshot,bundle,coefficients)
    return {**result,'research_variant':'v5_same_close_price_confirmed_direction'}
