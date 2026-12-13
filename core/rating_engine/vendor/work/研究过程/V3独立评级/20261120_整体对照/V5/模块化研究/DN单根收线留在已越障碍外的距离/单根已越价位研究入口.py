from pathlib import Path
import sys
from unittest.mock import patch
from 已越报价与收盘回吐 import Context, digest, mark, observed_prices, PTMarketInput

PREV=Path(__file__).resolve().parent.parent/'77例支线的LK价位对齐与SF父窗独立组装'
sys.path.insert(0,str(PREV))
from 同一入口的联合研究推理 import predict as previous_predict
import v5_gap_market_replay as gap

def predict(snapshot,bundle,coefficients,side_model,contours,parent_model,sf_head,cached=None):
    old_stage=gap.infer_market
    calls=[]
    def grade_momentum(market_snapshot,*models):
        result=old_stage(market_snapshot,*models)
        ctx=Context.freeze(market_snapshot['dataset'],result['bar'],result['direction'])
        assert digest(ctx.dataset)==result['entry_sha']
        first=result['momentum']['start']
        inputs=PTMarketInput().produce(ctx,contours.selector)
        prices=observed_prices(ctx,first,inputs.facts.get('selected_center'),inputs.spans.get('reaction_window'))
        fact=mark(ctx,first,prices)
        prior=result['grades']['dn']
        grade='A' if prior=='S' and fact.get('signal') else prior
        calls.append(dict(sha=result['entry_sha'],first=first,fact=fact,before=prior,after=grade))
        return {**result,'grades':{**result['grades'],'dn':grade}}
    with patch.object(gap,'infer_market',grade_momentum):
        result=previous_predict(snapshot,bundle,coefficients,side_model,contours,parent_model,sf_head,cached=cached)
    assert len(calls)==1 and calls[0]['sha']==result['entry_sha']
    return {**result,'DN已越价位核验':calls[0],'research_variant':'v5_dn_close_beyond_crossed_obstacle'}
