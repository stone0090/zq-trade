import unittest
from unittest.mock import patch
import numpy as np
from .contracts import Context,digest
from .parent_anchor import anchored_descriptors,arrays,descriptors,rank,select
from .parent_pairwise import rank as control_rank
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler


class ParentAnchorTest(unittest.TestCase):
    def context(self):
        ds=dict(symbol='TEST',bars=[dict(time=str(i),Open=10+np.sin(i/5)-.03,
            High=10+np.sin(i/5)+.2,Low=10+np.sin(i/5)-.2,Close=10+np.sin(i/5)) for i in range(150)])
        return Context.freeze(ds,130,'long')

    def test_only_normalization_fields_change(self):
        ctx=self.context();data=arrays(ctx.dataset['bars'],ctx.side)
        a=descriptors(data,20,129);b=anchored_descriptors(data,20,129)
        np.testing.assert_array_equal(a[[0,1,*range(9,16)]],b[[0,1,*range(9,16)]])
        floor,roof=np.quantile(data[3][98:130],[.08,.92]);unit=max(np.median((data[1]-data[2])[69:130]),1e-8)
        self.assertAlmostEqual(b[6],(data[3][20]-floor)/max(roof-floor,unit))

    def test_mirror_and_scale(self):
        ctx=self.context();ds=ctx.dataset
        other={**ds,'bars':[{**b,'Open':50-2*b['Open'],'Close':50-2*b['Close'],
            'High':50-2*b['Low'],'Low':50-2*b['High']} for b in ds['bars']]}
        a=anchored_descriptors(arrays(ds['bars'],'long'),20,129)
        b=anchored_descriptors(arrays(other['bars'],'short'),20,129)
        np.testing.assert_allclose(a,b,atol=1e-10)

    def test_control_rank_unchanged(self):
        ctx=self.context();pool=[[20,129],[45,129],[75,129]]
        vectors=[descriptors(arrays(ctx.dataset['bars'],ctx.side),*p) for p in pool]
        diff=[vectors[0]-vectors[1],vectors[0]-vectors[2]]
        head=make_pipeline(StandardScaler(),LogisticRegression()).fit([*diff,*[-v for v in diff]],[1,1,0,0])
        self.assertEqual(rank(ctx,pool,head,False),{k:v for k,v in control_rank(ctx,pool,head).items() if k!='independence_verified'})

    def test_data_after_candidate_end_cannot_change_facts(self):
        ctx=self.context();data=arrays(ctx.dataset['bars'],ctx.side)
        a=anchored_descriptors(data,20,129)
        for row in ctx.dataset['bars'][130:]:row.update(Open=1e9,Close=1e9,High=1e9,Low=1e9)
        b=anchored_descriptors(arrays(ctx.dataset['bars'],ctx.side),20,129)
        np.testing.assert_array_equal(a,b)

    def test_real_assembly_excludes_nine_bar_candidate(self):
        ctx=self.context();snap=dict(dataset=ctx.dataset,sha256=digest(ctx.dataset))
        base=dict(main=[10,129],rear=None)
        def top(context,pool,head,anchored):return dict(chosen=pool[0] if pool else None)
        with patch('scripts.v3_benchmark.modular_v5.parent_anchor.propose',return_value=[[120,128],[110,129]]),\
             patch('scripts.v3_benchmark.modular_v5.parent_anchor.rank',side_effect=top):
            result,_=select(snap,'long',base,None,True)
        self.assertEqual(result['main'],[110,129])
