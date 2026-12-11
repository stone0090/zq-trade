import unittest
from unittest.mock import patch,Mock
from .parent_body_gate import continue_without_body
from .parent_shared_runtime import SharedParents,saved_form
from .contracts import digest
from . import research_runtime_v3 as parent,entry_assessment
from core import teacher_v3_runtime as runtime


class ParentBodyGateTest(unittest.TestCase):
    def fixture(self):
        bars=[dict(time=str(i),Open=8.,High=9.,Low=7.,Close=8.) for i in range(160)]
        dataset=dict(bars=bars,cutoff='159')
        accepted=dict(main=[100,159],rear=None)
        trace=dict(status='unchanged',target_center=8.,unit=.2)
        body=dict(status='unchanged',base=[100,159],chosen=[100,159],wide_seed=10.,unit=.2,old_seed=8.,search=[10,158])
        return dict(dataset=dataset,sha256=digest(dataset)),accepted,trace,body

    def test_disabled_gate_keeps_other_confirmation_rules(self):
        frozen,accepted,trace,body=self.fixture()
        good=[dict(peak=i,away=i+1,accepted=True) for i in [10,40,80]]
        with patch('scripts.v3_benchmark.modular_v5.parent_body_gate.measure_entry',return_value={'proposal_bars':1}),patch('scripts.v3_benchmark.modular_v5.parent_body_gate.old.completed_tests',return_value=good),patch('scripts.v3_benchmark.modular_v5.parent_body_gate.old.prepare_expanded',return_value=object()),patch('scripts.v3_benchmark.modular_v5.parent_body_gate.old.winner',return_value=(10.,.2)):
            result,evidence=continue_without_body(frozen,'long',accepted,trace,object(),body)
        self.assertEqual(result['main'],[20,159])
        self.assertEqual(evidence['status'],'earlier_outer_object_without_body_gate')
        self.assertEqual(body['chosen'],[100,159])

    def test_missing_three_tests_cannot_be_replaced_by_body_ablation(self):
        frozen,accepted,trace,body=self.fixture()
        with patch('scripts.v3_benchmark.modular_v5.parent_body_gate.measure_entry',return_value={'proposal_bars':1}),patch('scripts.v3_benchmark.modular_v5.parent_body_gate.old.completed_tests',return_value=[]):
            result,evidence=continue_without_body(frozen,'long',accepted,trace,object(),body)
        self.assertEqual(result,accepted)
        self.assertEqual(evidence['events'],[])

    def test_passed_body_reuses_all_frozen_downstream_decisions(self):
        frozen,accepted,trace,body=self.fixture();frozen['dataset']['bars'][-1].update(Open=9.,Close=11.)
        body.update(launch=159,chosen=[20,159],status='earlier_body_crossed_outer_object')
        with patch('scripts.v3_benchmark.modular_v5.parent_body_gate.measure_entry',return_value={'proposal_bars':1}),patch('scripts.v3_benchmark.modular_v5.parent_body_gate.old.completed_tests') as events:
            result,_=continue_without_body(frozen,'long',accepted,trace,object(),body)
        self.assertEqual(result['main'],[20,159]);events.assert_not_called()

    def test_passed_body_can_return_before_short_proof_window_is_serialized(self):
        frozen,accepted,trace,body=self.fixture();frozen['dataset']['bars'][-1].update(Open=9.,Close=11.)
        with patch('scripts.v3_benchmark.modular_v5.parent_body_gate.measure_entry',return_value={'proposal_bars':1}),patch('scripts.v3_benchmark.modular_v5.parent_body_gate.old.completed_tests') as events:
            result,_=continue_without_body(frozen,'long',accepted,trace,object(),body)
        self.assertEqual(result,accepted);events.assert_not_called()

    def test_shared_binding_and_runtime_restore_on_exception(self):
        shared=SharedParents(object());bundle=Mock();bundle.pt={'selector':shared.selector}
        old_runtime=runtime.select_structure;old_factory=parent.context_scope;old_assess=entry_assessment.context_scope
        with self.assertRaisesRegex(RuntimeError,'sentinel'):
            with shared.bindings(),shared.context_scope(bundle),shared.context_scope(bundle):
                self.assertEqual(runtime.select_structure,shared.select)
                raise RuntimeError('sentinel')
        self.assertIs(runtime.select_structure,old_runtime)
        self.assertIs(parent.context_scope,old_factory);self.assertIs(entry_assessment.context_scope,old_assess)
        self.assertEqual(shared.depth,0)

    def test_loaded_json_key_types_do_not_change_live_structure_evidence(self):
        frozen,accepted,trace,_=self.fixture();accepted['evidence']={'comparisons':{20:{'valid':True}}}
        chosen={**accepted,'main':[20,159]}
        decision=saved_form(dict(raw=accepted,accepted=accepted,body={'structure':chosen}))
        shared=SharedParents(object(),{(frozen['sha256'],'long'):decision},'body')
        with patch('scripts.v3_benchmark.modular_v5.parent_shared_runtime.raw_select',return_value=accepted),patch('scripts.v3_benchmark.modular_v5.parent_shared_runtime.accepted_select',return_value=(accepted,trace)) as producer:
            result=shared.select(frozen,'long')
            self.assertEqual(result['main'],[20,159]);self.assertIn(20,result['evidence']['comparisons'])
            self.assertEqual(shared.select(frozen,'long'),result)
        producer.assert_called_once()


if __name__=='__main__':unittest.main()
