from pathlib import Path
import sys
from unittest.mock import patch
from 逐次确认 import visits, classify
sys.path.insert(0, str(Path(__file__).resolve().parent.parent/'DL旧箱以外的往返和重建'))
import 旧区外往返研究入口 as prior


def assess(ctx, market):
    result = prior_assess(ctx, market)
    if 'band' not in result:
        return result
    observed = result['observation']
    trip = observed['both_endpoints']
    events = visits(ctx.dataset['bars'], result['band'], result['end'], ctx.side)
    ordered = classify(events, observed['query'], trip['start']-1, trip['points'][-1]+1, True)
    return {**result, 'veto': not ordered['keep'], 'tested': ordered}


prior_assess = prior.assess


def predict(snapshot, bundle, coefficients):
    with patch.object(prior, 'assess', assess):
        result = prior.predict(snapshot, bundle, coefficients)
    return {**result, 'research_variant':'dl_external_round_trip_confirmed_test'}
