import unittest
from unittest.mock import patch
from copy import deepcopy
import numpy as np
from .contracts import digest
from .parent_archived_rbf import ArchivedKernelRankings,direct_rank
from .parent_archived_rbf_runtime import ArchivedRBFParents
from .parent_evidence_domain import DomainParents
from . import parent_evidence_runtime


class NonlinearMargin:
    n_features_in_=22
    classes_=np.asarray([False,True])
    def decision_function(self,X):return X[:,0]+np.sin(X[:,1])+.25


class ArchivedKernelTests(unittest.TestCase):
    def inputs(self):
        ds=dict(bars=[dict(Close=10,time=str(i)) for i in range(100)],cutoff='99');a=np.zeros(22);b=a.copy();b[0]=1.;return dict(dataset=ds,sha256=digest(ds)),[([10,99],a),([20,99],b)]

    def test_exact_archived_prediction_reused_without_kernel_call_and_isolated(self):
        frozen,rows=self.inputs();model=NonlinearMargin();ranking=direct_rank(rows,model);cache=ArchivedKernelRankings(model,'h'*64);cache.add_prediction(frozen['sha256'],'long',rows,ranking,{'path':'completed_prediction'})
        with patch('scripts.v3_benchmark.modular_v5.parent_archived_rbf.strengths',side_effect=AssertionError('must not rerun completed prediction')):
            result=cache.rank(frozen,'long',rows);self.assertEqual(result,ranking);result['chosen'][0]=999;self.assertEqual(cache.rank(frozen,'long',rows),ranking)

    def test_market_direction_vector_and_order_changes_cannot_reuse(self):
        frozen,rows=self.inputs();cache=ArchivedKernelRankings(NonlinearMargin(),'h'*64);cache.add_prediction(frozen['sha256'],'long',rows,direct_rank(rows,cache.model),{})
        changed=deepcopy(frozen['dataset']);changed['bars'][-1]['Close']=11;new=dict(dataset=changed,sha256=digest(changed));vectors=[(s,v+1) for s,v in rows]
        for snap,side,pool in ((new,'long',rows),(frozen,'short',rows),(frozen,'long',rows[::-1]),(frozen,'long',vectors)):cache.rank(snap,side,pool)
        self.assertEqual(cache.counts['new_kernel_inference'],4);self.assertEqual(cache.counts['archived_exact_inference'],0)

    def test_invalid_identity_or_pool_rejected(self):
        frozen,rows=self.inputs();cache=ArchivedKernelRankings(NonlinearMargin(),'h'*64)
        with self.assertRaises(ValueError):cache.rank({**frozen,'sha256':'bad'},'long',rows)
        with self.assertRaises(ValueError):cache.rank(frozen,'long',[([10,100],rows[0][1])])
        bad=direct_rank(rows,cache.model);bad['order']=bad['order'][:1]
        with self.assertRaises(ValueError):cache.add_prediction(frozen['sha256'],'long',rows,bad,{})

    def test_rank_binding_restores_on_exception(self):
        original=parent_evidence_runtime.rank_rows;shared=ArchivedRBFParents(object())
        with patch.object(DomainParents,'select',side_effect=RuntimeError('sentinel')):
            with self.assertRaisesRegex(RuntimeError,'sentinel'):shared.select({},'long')
        self.assertIs(parent_evidence_runtime.rank_rows,original)


if __name__=='__main__':unittest.main()
