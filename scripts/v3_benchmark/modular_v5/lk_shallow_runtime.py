"""Fixed shallow A/B LK head on the frozen14 facts; all old gates retained."""
from unittest.mock import patch
from .research_runtime_v4 import predict as original_predict
from .lk_posthead import candidate_scope
import v5_joint_replay as joint


def predict(snapshot,bundle,model,kernel):
    calls=[]
    with candidate_scope(model,kernel):
        original=joint.case_features
        def measured(ds,at,side,keys):
            r=original(ds,at,side,keys);calls.append(dict(at=at,side=side,input_sha=r['sha']))
            return r
        with patch.object(joint,'case_features',measured):result=original_predict(snapshot,bundle)
    assert calls==[dict(at=result['bar'],side=result['direction'],input_sha=result['entry_sha'])]
    return {**result,'lk_input_calls':calls,'research_variant':'frozen14_LK_shallow_forest_trial'}
