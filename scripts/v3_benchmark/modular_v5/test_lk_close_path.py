import unittest
from copy import deepcopy
import numpy as np
from .contracts import Context
from .lk_close_path import measure, FEATURES, PATH
from .lk_partial import partial


class ClosePathTests(unittest.TestCase):
    def inputs(self):
        bars=[]
        for i,c in enumerate([12,11,10,9,8,9,10,11,10,9,10,11,10,10,11]):
            bars.append(dict(Open=c-.1,Close=c,High=c+.3,Low=c-.3,time=str(i)))
        ds=dict(symbol='SYNTHETIC',bars=bars,cutoff=bars[-1]['time'])
        ctx=Context.freeze(ds,14,'long')
        obs=partial(Context.freeze(ds,14,'long',(0,14)))
        return ctx,obs

    def test_owned_path_and_old_columns(self):
        c,o=self.inputs();r=measure(c,o)
        self.assertEqual(tuple(r.facts['observation']['facts']),FEATURES)
        self.assertEqual(len(r.facts['path']),64)
        self.assertEqual(r.facts['observation']['facts']['posthead_median'],o['facts']['posthead_median'])
        self.assertEqual(r.spans,{'measurement':[0,14]})
        self.assertEqual(r.facts['samples'],64)

    def test_future_changes_do_not_enter_and_affine_mirror(self):
        c,o=self.inputs();r=measure(c,o);values=list(r.facts['path'].values())
        for scale,offset,side in [(3.,10.,'long'),(-2.,100.,'short')]:
            ds=deepcopy(c.dataset)
            for b in ds['bars']:
                hi,lo=b['High'],b['Low']
                for k in ('Open','Close'):b[k]=offset+scale*b[k]
                b['High']=max(offset+scale*hi,offset+scale*lo)
                b['Low']=min(offset+scale*hi,offset+scale*lo)
            ctx=Context.freeze(ds,14,side);ob=partial(Context.freeze(ds,14,side,(0,14)))
            np.testing.assert_allclose(list(measure(ctx,ob).facts['path'].values()),values,rtol=1e-12,atol=1e-12)
        ds=deepcopy(c.dataset);ds['bars'].append(dict(Open=1e6,High=2e6,Low=1.,Close=1e6,time='future'))
        self.assertEqual(measure(Context.freeze(ds,14,'long'),o),r)

    def test_missing_and_foreign_observation_rejected(self):
        c,o=self.inputs();self.assertEqual(measure(c,None).status,'missing_evidence')
        bad=deepcopy(o);bad['facts']['posthead_median']+=1
        with self.assertRaises(ValueError):measure(c,bad)
        bad=deepcopy(o);bad['span'][1]=15
        with self.assertRaises(ValueError):measure(c,bad)
        with self.assertRaises(ValueError):measure(Context.freeze(c.dataset,14,'long',(0,14)),o)


if __name__=='__main__':unittest.main()
