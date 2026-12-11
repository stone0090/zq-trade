import unittest
from .model_diagnostics import canonical
from .locator_consensus import choose
from .contracts import score_case


class ScoringDiagnosticsTest(unittest.TestCase):
    def test_majority_has_fixed_tie_behavior(self):
        self.assertEqual(choose([4,7,7]),7)
        self.assertEqual(choose([4,4,7]),4)
        self.assertEqual(choose([4,6,7]),4)
        with self.assertRaises(ValueError):choose([4,7])

    def test_same_tail_does_not_prove_same_full_context(self):
        ds=dict(symbol='TEST',market='us',period='1h',timezone='UTC')
        a=dict(id=1,time='t1',Open=1,High=2,Low=0,Close=1,Volume=100)
        b={**a,'id':9}
        self.assertEqual(canonical(ds,[a]),canonical(ds,[b]))
        earlier={**a,'time':'t0'}
        self.assertNotEqual(canonical(ds,[a]),canonical(ds,[earlier,b]))

    def test_grade_improvement_at_wrong_clock_cannot_rescue_exact_case(self):
        cells=[dict(dim='dl',at=1,side='long',reference='S'),dict(dim='sf',at=2,side='long',reference='3rd')]
        result=score_case(dict(bar=1,direction='long',grades={'dl':'S','sf':'3rd'}),cells)
        self.assertFalse(result['exact']);self.assertEqual(result['correct'],1)


if __name__=='__main__':unittest.main()
