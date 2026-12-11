import unittest
from copy import deepcopy
from .receipt_facts import restore_fixed_details

class ReceiptFactsTest(unittest.TestCase):
    def row(self):return dict(input_sha='market',at=10,side='long',parent=[1,9],rear=None,grades=dict(dl='S',pt='A',lk='B',sf='2nd',ty='C'),pt_review={},lk_AB15_observation=None)
    def test_absent_field_restored_but_explicit_missing_preserved(self):
        original=self.row();missing=deepcopy(original);del missing['lk_AB15_observation'];r,added=restore_fixed_details(missing,original);self.assertIn('lk_AB15_observation',r);self.assertIsNone(r['lk_AB15_observation']);self.assertEqual(added,['lk_AB15_observation']);self.assertNotIn('lk_AB15_observation',missing)
    def test_downstream_change_does_not_change_earlier_fact_or_grade(self):
        original=self.row();current=deepcopy(original);current['grades']['ty']='A';r,added=restore_fixed_details(current,original);self.assertEqual(r,current);self.assertFalse(added)
    def test_context_result_and_existing_fact_conflicts_rejected(self):
        original=self.row()
        for key,value in [('input_sha','other'),('parent',[2,9]),('lk_AB15_observation',{'facts':'other'})]:
            current=deepcopy(original);current[key]=value
            with self.assertRaises(ValueError):restore_fixed_details(current,original)

if __name__=='__main__':unittest.main()
