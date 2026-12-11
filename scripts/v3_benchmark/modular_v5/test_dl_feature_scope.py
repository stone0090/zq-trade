import unittest
from unittest.mock import Mock
import numpy as np
from .dl_feature_scope import DLFeatureHead,keep,EVENT,OLD_GRADES
from .dl_context_roles import measure
from .contracts import Context


class DLInputScopeTest(unittest.TestCase):
    def setUp(self):self.names=list(EVENT)+['p'+str(i) for i in range(66)]
    def test_independent_column_groups_and_exact_order(self):
        self.assertEqual(len(keep(self.names,'control')),83);self.assertEqual(len(keep(self.names,'no_event')),72);self.assertEqual(len(keep(self.names,'no_old_grades')),77);self.assertEqual(len(keep(self.names,'no_both')),66)
        x=np.arange(166).reshape(2,83);head=DLFeatureHead(Mock(),self.names,'no_both');z=x.copy();z[:,:11]=-1;z[:,-6:]=-2;np.testing.assert_array_equal(head.transform(x),head.transform(z));np.testing.assert_array_equal(head.transform(x),x[:,11:77])
    def test_no_output_or_dimension_change_at_bridge(self):
        model=Mock();model.classes_=np.array(['C','S']);model.predict.return_value=np.array(['C']);h=DLFeatureHead(model,self.names,'no_old_grades');np.testing.assert_array_equal(h.predict(np.zeros((1,83))),['C']);np.testing.assert_array_equal(h.classes_,['C','S']);self.assertEqual(model.predict.call_args.args[0].shape,(1,77))
        with self.assertRaises(ValueError):h.predict(np.zeros((1,82)))
        with self.assertRaises(ValueError):keep(self.names,'tuned')
    def test_counts_are_evidence_with_distinct_windows_and_no_grade(self):
        bars=[dict(Open=50+(i%10)/10,High=51+(i%10)/10,Low=49+(i%10)/10,Close=50+(i%10)/10,time=str(i)) for i in range(151)];ds=dict(symbol='SYN',period='1h',cutoff='150',bars=bars);ctx=Context.freeze(ds,140,'long',[110,140]);r=measure(ctx)
        self.assertEqual(r.status,'measured');self.assertIsNone(r.grade);self.assertEqual(r.facts['counts']['selected_structure'],31);self.assertTrue(r.facts['selected_structure_includes_event']);self.assertEqual(r.facts['independence'],'not_established');self.assertEqual(r.spans['balance_envelope_32'][1],139)
        bars[150]['Close']=9999;self.assertEqual(r,measure(Context.freeze(ds,140,'long',[110,140])))
