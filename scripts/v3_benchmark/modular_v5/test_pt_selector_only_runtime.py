import unittest
from unittest.mock import patch
from types import SimpleNamespace
from . import pt_witness_binding as binding
from .pt_selector_only_runtime import selector_scope,selection_evidence


class SelectorScopeTests(unittest.TestCase):
    def test_price_changes_without_switching_grader_margin_units(self):
        old=SimpleNamespace(predict=lambda X:[.1,2.1]);new=SimpleNamespace(predict=lambda X:[-.1,-.9]);options=[dict(x=[1]*8,grade_features=[10]*35),dict(x=[2]*8,grade_features=[20]*35)]
        x=selection_evidence((options,1.),old,new)
        self.assertEqual(x[:35],[20]*35);self.assertEqual(x[35:43],[2]*8);self.assertEqual(x[-2:],[2,2.])

    def test_only_PT_review_gets_new_selector_and_restore_on_error(self):
        old=object();new=object();grader=object();seen=[]
        def review(ds,at,side,grades,head,stops,*args):seen.append(head);return grades,{}
        ds=dict(symbol='SYNTHETIC',bars=[dict(Open=1,High=2,Low=.5,Close=1,time='0')],cutoff='0');head=dict(selector=old,grader=grader)
        with patch.object(binding,'review',review),patch('scripts.v3_benchmark.modular_v5.pt_selector_only_runtime.measured_object',return_value={'test':'same selected object'}):
            before=binding.review
            with self.assertRaisesRegex(RuntimeError,'sentinel'):
                calls=[]
                with selector_scope(new,calls):
                    binding.review(ds,0,'long',{'pt':'A'},head,{},'reaction')
                    binding.review(ds,0,'short',{'pt':'A'},head,{},'reaction')
                    binding.review(ds,0,'long',{'pt':'C'},head,{},'reaction')
                    self.assertIs(head['selector'],old);raise RuntimeError('sentinel')
            self.assertIs(binding.review,before)
        self.assertIs(seen[0]['selector'],new);self.assertIs(seen[0]['grader'],grader)
        self.assertIs(seen[1],head);self.assertIs(seen[2],head)
        self.assertEqual([c['selector_replaced'] for c in calls],[True,False,False])


if __name__=='__main__':unittest.main()
