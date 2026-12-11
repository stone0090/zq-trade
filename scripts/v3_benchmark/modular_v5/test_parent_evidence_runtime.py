import unittest
from types import SimpleNamespace
from unittest.mock import patch
from .contracts import Context,digest
from .parent_evidence_runtime import EvidenceParents,guarded_choice,trace_prefixes,same_responses
from . import research_runtime_v3,entry_assessment
from core import teacher_v3_runtime as runtime


class EvidenceParentRuntimeTests(unittest.TestCase):
    def data(self):return dict(symbol='SYNTHETIC',bars=[dict(Open=10,High=11,Low=9,Close=10,time=str(i)) for i in range(100)],cutoff='99')

    def test_guard_preserves_rear_and_missing_domain(self):
        accepted=dict(main=[10,99],rear=[80,99],evidence={'unchanged':True})
        self.assertEqual(guarded_choice(accepted,[20,98]),(accepted,'original_rear_not_contained'))
        chosen,_=guarded_choice(accepted,[20,99]);self.assertEqual(chosen['rear'],[80,99]);self.assertEqual(chosen['evidence'],accepted['evidence'])
        empty=dict(main=None,rear=None);self.assertEqual(guarded_choice(empty,[20,99])[0],empty)

    def test_immutable_cache_complete_trace_and_response_reuse(self):
        ds=self.data();snap=dict(dataset=ds,sha256=digest(ds));raw=dict(main=[8,99],rear=None,evidence={'raw':True});root='scripts.v3_benchmark.modular_v5.parent_evidence_runtime.'
        with patch(root+'raw_select',return_value=raw) as called,patch(root+'accepted_select',return_value=(raw,{})),patch(root+'rank_rows',return_value=dict(chosen=[10,98],order=[])):
            s=EvidenceParents(object(),model=object(),arm='test');s.pool=SimpleNamespace(produce=lambda ctx:SimpleNamespace(status='measured',facts={'candidates':[dict(span=[10,98],features22=[0.]*22)]}))
            answer=s.select(snap,'long');answer['main'][0]=999;self.assertEqual(s.select(snap,'long')['main'],[10,98]);trace=trace_prefixes(ds,s);self.assertTrue(same_responses(ds,trace,s))
            trace['calls'][0]['answer_sha']='wrong';self.assertFalse(same_responses(ds,trace,s))
            control=EvidenceParents(s.selector,base_cache=s.base_cache);self.assertEqual(control.select(snap,'long')['main'],[8,99]);self.assertEqual(called.call_count,1)

    def test_scope_restored_on_exception(self):
        selector=object();s=EvidenceParents(selector);original=runtime.select_structure;a=research_runtime_v3.context_scope;b=entry_assessment.context_scope
        with self.assertRaisesRegex(RuntimeError,'sentinel'):
            with s.bindings(),s.context_scope(SimpleNamespace(pt={'selector':selector})):raise RuntimeError('sentinel')
        self.assertIs(runtime.select_structure,original);self.assertIs(research_runtime_v3.context_scope,a);self.assertIs(entry_assessment.context_scope,b);self.assertEqual(s.depth,0)


if __name__=='__main__':unittest.main()
