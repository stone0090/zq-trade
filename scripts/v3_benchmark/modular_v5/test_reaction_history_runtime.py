import unittest
from unittest.mock import patch
import numpy as np
from .contracts import digest
from .reaction_history_runtime import SourceClockFacts,install
from . import clock_measured_gate


class SourceClockRuntimeTests(unittest.TestCase):
    def inputs(self):
        ds=dict(bars=[dict(time='0',Close=1.)],cutoff='0');X=np.zeros((2,16));coords=[[0,'long',1.,1.],[0,'short',1.,1.]]
        return ds,X,coords,SourceClockFacts({digest(ds):dict(coords=coords,original16=X,extra=np.asarray([np.nan,0.]))})

    def test_raw16_preserved_and_zero_differs_from_missing(self):
        ds,X,coords,cache=self.inputs();Z=cache.enrich(ds,coords,X);np.testing.assert_array_equal(Z[:,:16],X);self.assertTrue(np.isnan(Z[0,16]));self.assertEqual(Z[1,16],0.)
        with self.assertRaises(ValueError):cache.enrich(ds,coords[::-1],X)
        with self.assertRaises(ValueError):cache.enrich(ds,coords,X+1)
        with self.assertRaises(ValueError):cache.enrich({**ds,'expected_clock':0},coords,X)

    def test_scope_restores_even_when_inference_fails(self):
        ds,X,coords,cache=self.inputs();old=clock_measured_gate.enrich
        with self.assertRaises(RuntimeError):
            with cache.scope():
                self.assertEqual(clock_measured_gate.enrich(ds,coords,X)[1,16],0.);raise RuntimeError('sentinel')
        self.assertIs(clock_measured_gate.enrich,old);bundle=object();self.assertIs(install(bundle,None),bundle)


if __name__=='__main__':unittest.main()
