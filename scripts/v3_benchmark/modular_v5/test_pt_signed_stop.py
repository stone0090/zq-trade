import unittest
from unittest.mock import patch
import numpy as np
from .contracts import Context
from .pt_signed_input import SignedPTInputProducer
from .pt_signed_runtime import review
from . import pt_policy,pt_retained_witness
from .test_lk_observation import dataset


class Rank:
    def predict(self,X):return np.zeros(len(X))


class Probability:
    def __init__(self,p,classes=(False,True)):self.p=p;self.classes_=np.asarray(classes)
    def predict_proba(self,X):return np.asarray([[1-self.p,self.p] for _ in X])


class SignedPTStopTest(unittest.TestCase):
    def exercise(self,LK):
        ds=dataset(10+np.sin(np.arange(120)));ctx=Context.freeze(ds,119,'short');p=SignedPTInputProducer();p._base[ctx.key]={'main':[10,118],'rear':None}
        head=dict(selector=Rank(),grader=Probability(.9,('A','B')));stops={k:Probability(.1) for k in ['facts','with_contour']}
        initial=dict(dl='S',pt='A',lk=LK,sf='2nd',ty='A',dn='S')
        gap=dict(at=110,previous_close=-10.,opened=-11.,closest_close=-10.8,separation=.5,unit=.5,launch=119)
        with patch.object(pt_policy,'verified_reactions',return_value=None),patch.object(pt_retained_witness,'evidence',return_value=None),patch.object(pt_policy,'unresolved_gap',return_value=gap),patch.object(pt_policy,'observations',return_value={'facts':[0.],'with_contour':[0.]}):
            return review(ds,119,'short',initial,head,stops,p)
    def test_real_frozen_policy_branch_stops_downstream_and_maps_gap_back(self):
        grades,trace=self.exercise('A');self.assertEqual(grades['pt'],'B');self.assertTrue(all(grades[k]=='不适用' for k in ['sf','ty','dn']))
        self.assertEqual(trace['gap']['previous_close'],10.);self.assertEqual(trace['gap']['opened'],11.);self.assertEqual(trace['gap']['closest_close'],10.8)
    def test_existing_B_LK_does_not_duplicate_that_downgrade_stop(self):
        grades,trace=self.exercise('B');self.assertEqual(grades['pt'],'B');self.assertEqual(grades['sf'],'2nd');self.assertNotIn('gap',trace)
