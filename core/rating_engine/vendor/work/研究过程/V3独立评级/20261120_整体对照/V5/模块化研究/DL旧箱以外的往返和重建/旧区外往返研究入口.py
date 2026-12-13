"""只依赖当次市场入口和程序所选目标带的隔离研究分支。"""
from pathlib import Path
import sys
from unittest.mock import patch

here=Path(__file__).resolve().parent
sys.path.insert(0,str(Path.cwd()/'scripts/v3_benchmark'))
sys.path.insert(0,str(here.parent/'公共入口_早次穿出后返回旧价带'))
from clock_return_runtime import predict as prior_predict
from scripts.v3_benchmark.modular_v5 import dl_same_band_bridge
from scripts.v3_benchmark.modular_v5.contracts import digest
from v3_entry_events import measure_entry
import v5_joint_replay as joint
from 旧区外返回 import external_trip


def assess(ctx, market):
    bars=ctx.dataset['bars']
    end=ctx.at-int(measure_entry(bars,ctx.side)['proposal_bars'])
    reading=external_trip(bars,end-89,end,'wick')
    trip=reading and reading['both_endpoints']
    receipt=dict(sha=digest(ctx.dataset),end=end,observation=reading,status=market.status,veto=False)
    if not trip or market.status!='measured':
        return receipt
    low,high=market.facts['selected_band']
    end=min(end,market.facts['launch_hypothesis']-1)
    def touches(a,b):
        return [i for i in range(a,b+1) if bars[i]['High']>=low and bars[i]['Low']<=high]
    q=reading['query']
    left=touches(max(0,q-89),q)
    right=touches(trip['points'][-1]+1,end)
    return dict(**{**receipt,'veto':not (left and right)},band=[low,high],left=left,right=right)


def predict(snapshot,bundle,coefficients):
    produce=dl_same_band_bridge.produce
    gate=joint.gated
    receipts=[]
    def observed(ctx,selector):
        market=produce(ctx,selector)
        receipts.append(assess(ctx,market))
        return market
    def gated(grades):
        assert len(receipts)==1
        return gate({**grades,'dl':'C'} if receipts[0]['veto'] else grades)
    with patch.object(dl_same_band_bridge,'produce',observed),patch.object(joint,'gated',gated):
        r=prior_predict(snapshot,bundle,coefficients)
    assert len(receipts)==1 and receipts[0]['sha']==r['entry_sha']
    return {**r,'research_variant':'dl_external_round_trip_target_touch','old_range':receipts[0]}
