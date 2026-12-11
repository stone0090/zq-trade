"""Guard consequential research invariants, not implementation details."""
import unittest
from .contracts import Context, ModuleResult, assemble, score_case
from .dl import assess


def market():
    return dict(symbol='TEST', period='1h', timezone='UTC', cutoff='later', bars=[
        dict(time=str(i), Open=10, High=12, Low=9, Close=11) for i in range(10)])


class ContractsTest(unittest.TestCase):
    def setUp(self):
        self.c = Context.freeze(market(), 8, 'long', (0,7))

    def results(self, **grades):
        return [ModuleResult(d, self.c.key, 'test', 'graded', {}, {}, g) for d,g in grades.items()]

    def test_future_is_cut_off_and_source_not_mutated(self):
        a=market(); b=market(); b['bars'][9]['Close']=999
        self.assertEqual(Context.freeze(a,8,'long',(0,7)).key, Context.freeze(b,8,'long',(0,7)).key)
        self.assertEqual(len(a['bars']),10)

    def test_answers_cannot_enter_market_context(self):
        with self.assertRaises(ValueError): Context.freeze({**market(),'reference':'S'},8,'long')

    def test_observation_without_launch_can_include_assessment_bar(self):
        self.assertEqual(Context.freeze(market(),8,'long',(0,8)).parent,(0,8))
        with self.assertRaises(ValueError): Context.freeze(market(),8,'long',(0,9))

    def test_confirmation_is_not_the_first_launch(self):
        c=Context.freeze(market(),8,'long',(0,5),launch=6)
        self.assertEqual(c.launch,6)
        with self.assertRaises(ValueError):Context.freeze(market(),8,'long',(0,7),launch=6)
        self.assertNotEqual(c.key,self.c.key)

    def test_duration_never_certifies_independence(self):
        ds=market();ds['bars']*=10
        c=Context.freeze(ds,99,'long',(0,89))
        self.assertEqual(assess(c).status,'measured')
        self.assertIsNone(assess(c).grade)
        self.assertEqual(assess(c,False).grade,'C')
        self.assertEqual(assess(c,True).grade,'S')
        self.assertEqual(assess(Context.freeze(ds,99,'long',(0,88)),True).grade,'C')

    def test_foreign_direction_and_future_evidence_rejected(self):
        r=ModuleResult('dl', self.c.key, 'test','measured',{}, {'bad':[0,9]})
        with self.assertRaises(ValueError): r.validate(self.c)
        with self.assertRaises(ValueError):
            self.results(dl='S')[0].validate(Context.freeze(market(),8,'short',(0,7)))

    def test_second_release_requires_adjustment_proof(self):
        r=self.results(dl='S',pt='A',lk='A',sf='2nd',ty='A',dn='S')
        self.assertEqual(assemble(r,self.c)['grades']['ty'],'待定')
        self.assertEqual(assemble(r,self.c,False)['grades']['ty'],'不适用')
        self.assertEqual(assemble(r,self.c,True)['grades']['dn'],'S')

    def test_upstream_veto_and_missing_evidence_remain_distinct(self):
        self.assertEqual(assemble(self.results(dl='C',ty='S',dn='S'),self.c)['grades']['dn'],'不适用')
        self.assertEqual(assemble([],self.c)['grades']['dn'],'待定')

    def test_clock_or_direction_error_invalidates_perfect_grade(self):
        cell=dict(dim='dl', at=8, side='long', reference='S')
        for at, side in [(7,'long'),(8,'short')]:
            self.assertFalse(score_case(dict(bar=at,direction=side,grades={'dl':'S'}),[cell])['exact'])
        self.assertTrue(score_case(dict(bar=8,direction='long',grades={'dl':'S'}),[cell])['exact'])

    def test_empty_and_duplicate_references_are_not_free_points(self):
        with self.assertRaises(ValueError): score_case({},[])
        c=dict(dim='dl',at=8,side='long',reference='S')
        with self.assertRaises(ValueError): score_case(dict(bar=8,direction='long',grades={'dl':'S'}),[c,c])


if __name__ == '__main__': unittest.main()
