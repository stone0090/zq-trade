import unittest
from copy import deepcopy
from .contracts import Context
from .ty_candidates import frame,observation,produce
from v5_terminal_span import measure

class TYCandidatesTest(unittest.TestCase):
    def data(self):return dict(bars=[dict(time=str(i),Open=20+i*.03,Close=20.01+i*.03+(i%3)*.01,High=20.2+i*.03,Low=19.8+i*.03) for i in range(100)],cutoff='99')
    def test_exact_inherited_measurement_and_twelve_alternatives(self):
        ds=self.data();f=frame(ds['bars'],'long');self.assertEqual(len(f['candidates']),12);self.assertEqual(observation(f),measure(ds['bars'],'long'));self.assertEqual(len({tuple(r['span']) for r in f['candidates']}),12)
    def test_public_facts_never_expose_DN_columns_or_grades(self):
        r=produce(Context.freeze(self.data(),99,'long'));self.assertEqual(r.status,'measured');self.assertIsNone(r.grade)
        for c in r.facts['candidates']:self.assertEqual(len(c['prior_facts']),11);self.assertNotIn('facts14',c);self.assertNotIn('launch_body_advance',c['prior_facts'])
    def test_future_prefix_is_not_visible(self):
        ds=self.data();before=produce(Context.freeze(ds,98,'long'));other=deepcopy(ds);other['bars'][99]['Close']=1e9;self.assertEqual(before,produce(Context.freeze(other,98,'long')))
    def test_missing_history_and_expected_bounds(self):
        ds=self.data();self.assertEqual(produce(Context.freeze(ds,20,'long')).status,'missing_evidence')
        with self.assertRaises(ValueError):produce(Context.freeze(ds,99,'long',[60,90]))

if __name__=='__main__':unittest.main()
