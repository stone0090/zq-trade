import sys
from unittest.mock import patch
from 形态与数值同源正反对照 import current,Context,digest,measure,np,get_module,vote
from 原等级覆盖与共识配对 import grade
sys.path.insert(0,str(current))
from 方向确认研究入口 import predict as previous
from scripts.v3_benchmark.modular_v5 import lk_ab_partial_runtime as split

class PairedContours:
    def __init__(self,training):
        self.rows,self.by_id,self.scales,self.groups,self.allowed=training
        self.samples=np.array([list(r['path_result']['facts']['path'].values()) for r in self.rows])
        self.module=get_module()
    def assess(self,ctx,obs):
        measured=measure(ctx,obs)
        pairs=[]
        if measured.status=='measured':
            x=np.array(list(measured.facts['path'].values()))
            _,cost=self.module.distances(x,self.samples)
            pairs=self.module.vote(cost,self.rows,self.groups)['source_votes']
        return vote(obs,pairs,self.by_id,self.scales)

def predict(snapshot,bundle,coeff,side_model,contours,cached=None):
    original_obs=split.observe;original_pick=split.pick
    facts=[];picks=[]
    def observe(ds,at,side):
        obs=original_obs(ds,at,side)
        ctx=Context.freeze(ds,at,side)
        arms,pairs=contours.assess(ctx,obs)
        facts.append(dict(sha=digest(ctx.dataset),at=at,side=side,arms=arms,pairs=pairs))
        return obs
    def pick(evidence,raw):
        assert len(facts)==1
        base=original_pick(evidence,raw)
        chosen=grade(base,raw,facts[0]['arms'],True,True)
        picks.append(dict(raw=raw,base=base,chosen=chosen))
        return chosen
    with patch.object(split,'observe',observe),patch.object(split,'pick',pick):
        out=previous(snapshot,bundle,coeff,side_model,cached=cached)
    assert len(facts)==1 and picks and facts[0]['sha']==out['entry_sha']
    return {**out,'LK_whole_contour':dict(**facts[0],picks=picks),'research_variant':'lk_pair_confirm_or_restore'}

