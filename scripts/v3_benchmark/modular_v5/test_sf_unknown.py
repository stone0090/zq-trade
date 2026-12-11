import unittest
from .sf_unknown_benchmark import training_rows,score


class SFUnknownTest(unittest.TestCase):
    def test_unmarked_second_release_candidate_is_not_negative(self):
        charts=[dict(stage='2nd',targets=[[10,15]],runs=[(11,15,[1.,2.]),(30,40,[999.,999.])]),
                dict(stage='1st',targets=[],runs=[(3,4,[-1.,-2.]),(8,9,[-3.,-4.])])]
        X,y,w=training_rows(charts)
        self.assertNotIn([999.,999.],X);self.assertEqual(y,[True,False,False])
        self.assertAlmostEqual(sum(v for v,label in zip(w,y) if label),1.)
        self.assertAlmostEqual(sum(v for v,label in zip(w,y) if not label),1.)

    def test_unavailable_model_does_not_prove_absence(self):
        self.assertEqual(training_rows([dict(stage='2nd',targets=[[10,15]],runs=[(11,15,[1.,2.])])]),([],[],[]))
        self.assertEqual(score(None,dict(runs=[(1,2,[1.,2.])])),(None,None))


if __name__=='__main__':unittest.main()
