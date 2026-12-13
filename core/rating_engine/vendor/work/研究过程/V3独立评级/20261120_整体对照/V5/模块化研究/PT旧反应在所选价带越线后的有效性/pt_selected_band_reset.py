"""Research-only modification of the legacy witness in a dedicated replay process."""
from dataclasses import replace
from unittest.mock import patch
from scripts.v3_benchmark.modular_v5 import pt_witness_binding, research_runtime_v14

VERSION='v14-pt-selected-band-reset'
original_assess=pt_witness_binding.assess

def assess(context,selected_band,proof):
    result=original_assess(context,selected_band,proof)
    if not result.facts.get('allow_legacy_protection'):
        return result
    start,end=proof['parent']
    bars=context.dataset['bars']
    last=max((i for i in range(start,end+1) if bars[i]['Close']>selected_band[1]),default=start-1)
    retained=[i for i in proof['pivots'] if i>last]
    return replace(result,algorithm='pt_witness_selected_close_reset',
        facts={**result.facts,'allow_legacy_protection':len(retained)>=3,
            'last_selected_close_above':None if last<start else last,'remaining_pivots':retained}).validate(context)

def predict(snapshot,bundle):
    with patch.object(pt_witness_binding,'assess',assess):
        result=research_runtime_v14.predict(snapshot,bundle)
    return {**result,'research_variant':VERSION}
