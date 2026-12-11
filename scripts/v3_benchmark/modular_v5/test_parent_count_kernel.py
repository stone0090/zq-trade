import tempfile,unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch
import numpy as np
from sklearn.preprocessing import StandardScaler
from sklearn.metrics.pairwise import rbf_kernel
from .contracts import Context,digest
from .parent_count_kernel import Frozen22PlusCountScaler,CountKernelJournal,counts
from . import test_parent_archived_rbf as fixtures


class Margin23(fixtures.NonlinearMargin):
    n_features_in_=23
    def decision_function(self,X):return super().decision_function(X)+X[:,22]/100


class ParentCountTests(unittest.TestCase):
    def test_duration_bounds_mirror_price_invariance_and_no_certification(self):
        ds=dict(bars=[dict(time=str(i),Close=float(i+1)) for i in range(140)],cutoff='139')
        spans=[[0,129],[100,129]];ctx=Context.freeze(ds,129,'long');np.testing.assert_array_equal(counts(ctx,spans),[130,30])
        other=deepcopy(ds)
        for b in other['bars']:b['Close']=500-3*b['Close']
        np.testing.assert_array_equal(counts(Context.freeze(other,129,'short'),spans),[130,30])
        for bad in ([[0,130]],[[0.,129]],[[-1,129]],[[129,129]]):
            with self.assertRaises(ValueError):counts(ctx,bad)
        with patch('scripts.v3_benchmark.modular_v5.parent_count_kernel.assess',wraps=__import__('scripts.v3_benchmark.modular_v5.dl',fromlist=['assess']).assess) as f:
            counts(ctx,spans)
            self.assertTrue(all(c.kwargs['independent'] is None for c in f.call_args_list))

    def test_original22_bit_exact_and_constant_extra_preserves_kernel(self):
        rng=np.random.default_rng(21);X=rng.normal(size=(17,22));old=StandardScaler().fit(X*3+7);before=deepcopy(old.__dict__);X23=np.c_[X,np.zeros(17)]
        scaler=Frozen22PlusCountScaler(old).fit(X23);Z=scaler.transform(X23);np.testing.assert_array_equal(Z[:,:22],old.transform(X))
        for k in ('mean_','var_','scale_'):np.testing.assert_array_equal(getattr(old,k),before[k])
        self.assertFalse(hasattr(scaler,'n_samples_seen_'));np.testing.assert_allclose(rbf_kernel(Z,gamma=.13),rbf_kernel(Z[:,:22],gamma=.13),rtol=1e-14,atol=1e-14)
        with self.assertRaises(ValueError):scaler.transform(X)

    def test_model23_journal_restart_schema_bounds_and_exact_raw22(self):
        frozen,rows=fixtures.ArchivedKernelTests().inputs()
        with tempfile.TemporaryDirectory() as folder:
            first=CountKernelJournal(Margin23(),'h'*64,folder,'s'*64);answer=first.rank(frozen,'long',rows)
            second=CountKernelJournal(Margin23(),'h'*64,folder,'s'*64)
            with patch('scripts.v3_benchmark.modular_v5.parent_count_kernel.strengths',side_effect=AssertionError('rerank')):self.assertEqual(second.rank(frozen,'long',rows),answer)
            with self.assertRaises(ValueError):CountKernelJournal(fixtures.NonlinearMargin(),'h'*64,folder,'s'*64)
            with self.assertRaises(ValueError):second.rank(frozen,'long',[([0,100],rows[0][1])])
            p=next(p for p in Path(folder).glob('*.json') if p.name!='manifest.json')
            from .audit import read
            r=read(p);self.assertEqual(len(r['rows'][0]['features22']),22);self.assertIn('model23',r['schema']);self.assertFalse(r['prediction']['independence_verified'])
            p.write_text(p.read_text()+' ')
            with self.assertRaises(ValueError):CountKernelJournal(Margin23(),'h'*64,folder,'s'*64)


if __name__=='__main__':unittest.main()
