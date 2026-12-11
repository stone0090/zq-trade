import unittest
from copy import deepcopy
import numpy as np
from .contracts import Context
from .lk_partial import partial,FEATURES
from .lk_head_coordinate import measure


class HeadCoordinateTests(unittest.TestCase):
    def inputs(self):
        closes=[12,11,10,9,8,9,10,11,10,9,10,11,10,10,11]
        ds=dict(symbol='SYNTHETIC',bars=[dict(Open=c-.1,Close=c,High=c+.3,Low=c-.3,time=str(i)) for i,c in enumerate(closes)],cutoff='14')
        ds['bars'][9]['Low']=6.
        return ds,Context.freeze(ds,14,'long'),partial(Context.freeze(ds,14,'long',(0,14)))

    def test_legacy_exact_and_only_coordinate_policy(self):
        ds,c,o=self.inputs();old=measure(c,o,'legacy');new=measure(c,o)
        self.assertEqual(old.facts['observation'],o)
        self.assertEqual(new.facts['physical_extreme'],9)
        self.assertEqual(new.facts['selected_head'],9)
        self.assertEqual(new.facts['head_level_policy'],'Unchanged median of close[head-1:head+2]; not wick price')
        self.assertEqual(new.facts['observation']['head'],9)
        self.assertEqual(tuple(new.facts['observation']['facts']),FEATURES)
        self.assertEqual(new.facts['observation']['posthead_context'],[10,14])

    def test_boundary_fallback_and_missing(self):
        ds,c,o=self.inputs();ds['bars'][-1]['Low']=1.
        c=Context.freeze(ds,14,'long');o=partial(Context.freeze(ds,14,'long',(0,14)));new=measure(c,o)
        self.assertEqual(new.facts['coordinate_policy'],'legacy_fallback_boundary_extreme')
        self.assertEqual(new.facts['observation'],o)
        self.assertEqual(measure(c,None).status,'missing_evidence')
        bad=deepcopy(o);bad['facts']['posthead_median']+=1
        with self.assertRaises(AssertionError):measure(c,bad)

    def test_mirror_and_affine_and_closed_prefix(self):
        ds,c,o=self.inputs();r=measure(c,o)
        for scale,offset,side in [(3.,20.,'long'),(-2.,100.,'short')]:
            z=deepcopy(ds)
            for b in z['bars']:
                hi,lo=b['High'],b['Low']
                for k in ('Open','Close'):b[k]=offset+scale*b[k]
                b['High']=max(offset+scale*hi,offset+scale*lo);b['Low']=min(offset+scale*hi,offset+scale*lo)
            ctx=Context.freeze(z,14,side);obs=partial(Context.freeze(z,14,side,(0,14)));q=measure(ctx,obs)
            self.assertEqual(q.facts['selected_head'],r.facts['selected_head'])
            np.testing.assert_allclose(list(q.facts['observation']['facts'].values()),list(r.facts['observation']['facts'].values()),rtol=1e-12,atol=1e-12)
        ds['bars'].append(dict(Open=1,High=1e6,Low=-1e6,Close=1,time='future'))
        self.assertEqual(measure(Context.freeze(ds,14,'long'),o),r)


if __name__=='__main__':unittest.main()
