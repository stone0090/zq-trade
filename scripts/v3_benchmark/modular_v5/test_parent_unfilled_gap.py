import unittest
from copy import deepcopy
from .contracts import Context
from .parent_unfilled_gap import measure,choose


class ParentGapTests(unittest.TestCase):
    def data(self):
        return dict(symbol='SYNTHETIC',bars=[dict(Open=c,Close=c,High=c+.3,Low=c-.3,time=str(i)) for i,c in enumerate([12,12,9,9.2,9.5,9.1,9.3])],cutoff='6')

    def test_gap_and_retest_and_unchanged_end(self):
        d=self.data();r=measure(Context.freeze(d,6,'long',(0,6)),5)
        self.assertEqual(r.facts['candidates'],[[0,6],[2,6]])
        self.assertEqual(choose(r),([2,6],'largest_unfilled_adverse_gap'))
        d['bars'][5].update(High=12.,Close=11.,Open=11.)
        r=measure(Context.freeze(d,6,'long',(0,6)),5)
        self.assertTrue(r.facts['full_adverse_gaps'][0]['fully_retested'])
        self.assertEqual(choose(r),([0,6],'no_unfilled_adverse_gap'))

    def test_closed_end_excludes_launch_retest_and_rear_guard(self):
        d=self.data();d['bars'][6]['High']=100.
        c=Context.freeze(d,6,'long',(0,6));r=measure(c,5)
        self.assertEqual(choose(r)[0],[2,6])
        self.assertEqual(choose(r,[1,3]),([0,6],'rear_not_contained'))
        self.assertEqual(choose(r,[3,4])[0],[2,6])
        self.assertEqual(choose(measure(c,6))[0],[0,6])
        with self.assertRaises(ValueError):measure(c,7)

    def test_mirror_affine_and_prefix(self):
        d=self.data();r=measure(Context.freeze(d,6,'long',(0,6)),5)
        z=deepcopy(d)
        for b in z['bars']:
            hi,lo=b['High'],b['Low']
            b['Open']=100-2*b['Open'];b['Close']=100-2*b['Close']
            b['High']=100-2*lo;b['Low']=100-2*hi
        q=measure(Context.freeze(z,6,'short',(0,6)),5)
        self.assertEqual(q.facts['candidates'],r.facts['candidates'])
        self.assertAlmostEqual(q.facts['unfilled_gaps'][0]['gap_over_unit'],r.facts['unfilled_gaps'][0]['gap_over_unit'])
        d['bars'].append(dict(Open=1,Close=1,High=1e6,Low=-1e6,time='future'))
        self.assertEqual(measure(Context.freeze(d,6,'long',(0,6)),5),r)
        self.assertEqual(measure(Context.freeze(d,6,'long'),5).status,'missing_evidence')


if __name__=='__main__':unittest.main()
