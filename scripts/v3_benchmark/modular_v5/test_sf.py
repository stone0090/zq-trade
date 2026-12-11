import unittest
from .contracts import Context,ModuleResult,assemble
from .sf import measure,assess


def data():
    return dict(symbol='TEST',bars=[dict(time=str(i),Open=10+i*.1,High=10.3+i*.1,Low=9.9+i*.1,Close=10.2+i*.1) for i in range(12)])


class SFTest(unittest.TestCase):
    def test_observation_and_actual_launch_have_different_adjustment_cutoffs(self):
        ds=data();a=Context.freeze(ds,10,'long',(0,10));b=Context.freeze(ds,10,'long',(0,8),launch=9)
        self.assertEqual(measure(a,[1,4]).spans['adjustment'],[5,10])
        self.assertEqual(measure(b,[1,4]).spans['adjustment'],[5,8])

    def test_found_candidate_and_missing_candidate_do_not_prove_stage(self):
        c=Context.freeze(data(),10,'long')
        self.assertIsNone(assess(c).grade)
        self.assertIsNone(assess(c,False,False,False).grade)
        self.assertEqual(assess(c,False,False,True).grade,'1st')
        self.assertEqual(assess(c,True,False).grade,'2nd')
        self.assertEqual(assess(c,None,True).grade,'3rd')

    def test_first_release_can_follow_accumulation_end(self):
        c=Context.freeze(data(),10,'long',(0,4),launch=9)
        result=measure(c,[5,7])
        self.assertTrue(result.facts['release_after_parent'])
        self.assertIsNone(result.facts['same_structure_verified'])
        self.assertEqual(result.spans['adjustment'],[8,8])

    def test_second_stage_cannot_supply_its_own_adjustment_proof(self):
        c=Context.freeze(data(),10,'long');r=assess(c,True,False)
        rows=[ModuleResult(d,c.key,'test','graded',{}, {},g) for d,g in
              [('dl','S'),('pt','A'),('lk','A'),('ty','A'),('dn','S')]]
        self.assertEqual(assemble(rows+[r],c)['grades']['ty'],'待定')
        self.assertIsNone(measure(c,[1,4]).facts['adjustment_sufficient'])

    def test_mirror_future_and_parent_scope(self):
        ds=data();short={**ds,'bars':[{**r,'Open':30-r['Open'],'High':30-r['Low'],
            'Low':30-r['High'],'Close':30-r['Close']} for r in ds['bars']]}
        a=Context.freeze(ds,10,'long',(0,8),launch=9);b=Context.freeze(short,10,'short',(0,8),launch=9)
        x=measure(a,[1,4]).facts;y=measure(b,[1,4]).facts
        for k in ('release_height','release_net','drawback','adjustment_range_ratio'):
            self.assertAlmostEqual(x[k],y[k])
        ds['bars'][11]['Close']=999
        self.assertEqual(x,measure(Context.freeze(ds,10,'long',(0,8),launch=9),[1,4]).facts)
        with self.assertRaises(ValueError):measure(a,[1,9])


if __name__=='__main__':unittest.main()
