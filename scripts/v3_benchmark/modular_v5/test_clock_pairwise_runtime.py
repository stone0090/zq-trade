import unittest
from dataclasses import dataclass
from unittest.mock import patch
import numpy as np
from .clock_pairwise_runtime import install,predict
from .clock_pairwise import PairwiseClockHead


@dataclass(frozen=True)
class Node:
    previous:object
    TY_model:object


class ClockRuntimeTests(unittest.TestCase):
    def test_only_nested_clock_bundle_replaced(self):
        old12=object();TY=object();old13=Node(old12,TY);bundle=Node(old13,TY);model=type('Model',(),dict(n_features_in_=17,classes_=np.asarray([False,True])))();new12=object()
        self.assertIs(install(bundle,None),bundle)
        with patch('scripts.v3_benchmark.modular_v5.clock_pairwise_runtime.install_clocks',return_value=new12) as change:
            updated=install(bundle,model);self.assertIs(updated.TY_model,TY);self.assertIs(updated.previous.TY_model,TY);self.assertIs(updated.previous.previous,new12);self.assertIs(bundle.previous.previous,old12);args,kwargs=change.call_args;self.assertEqual(args,(old12,));self.assertIsInstance(kwargs['head17'],PairwiseClockHead);self.assertEqual(set(kwargs),{'head17'})

    def test_full_delegate_keeps_snapshot_and_records_trial_attribution(self):
        snapshot=object();bundle=object();changed=object();model=object()
        root='scripts.v3_benchmark.modular_v5.clock_pairwise_runtime.'
        with patch(root+'install',return_value=changed),patch(root+'original_predict',return_value={'research_variant':'prior14','grades':{'dl':'C'}}) as call:
            r=predict(snapshot,bundle,model);call.assert_called_once_with(snapshot,changed);self.assertEqual(r['source_research_variant'],'prior14');self.assertEqual(r['grades'],{'dl':'C'})


if __name__=='__main__':unittest.main()
