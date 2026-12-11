import unittest
from .onset_role_clock import candidate,front_watch


class InitiationRoleClockTest(unittest.TestCase):
    def fixture(self):
        bars=[dict(Open=9.,High=9.2,Low=8.7,Close=9.) for _ in range(9)]
        bars[4]=dict(Open=9.,High=9.9,Low=8.9,Close=9.8)
        bars[5]=dict(Open=9.8,High=10.4,Low=9.7,Close=10.3)
        bars[6]=dict(Open=11.,High=11.2,Low=10.9,Close=11.)
        bars[7]=dict(Open=11.,High=11.3,Low=11.,Close=11.1)
        bars[8]=dict(Open=11.1,High=12.,Low=11.,Close=11.8)
        # The reused entry extractor requires its historical 32-bar tail.
        return dict(bars=[dict(Open=9.,High=9.2,Low=8.7,Close=9.) for _ in range(40)]+bars),[(44,'long',10.,2.),(46,'long',10.,2.),(48,'long',10.,2.)]
    def test_confirmation_retrieval_maps_to_first_body_in_same_episode(self):
        ds,coords=self.fixture();i,t=candidate(ds,coords,2,1)
        self.assertEqual(i,0);self.assertEqual(t['candidate'],[44,'long']);self.assertEqual(t['first_close_passage'],45)
    def test_newly_advanced_second_push_cannot_be_called_first(self):
        ds,coords=self.fixture();coords[0]=(45,'long',10.,2.);ds['bars'][44].update(Open=10.5,Close=10.8,High=10.9,Low=10.4)
        i,_=candidate(ds,coords,2,1);self.assertEqual(i,2)
    def test_reset_below_object_and_different_episode_are_rejected(self):
        ds,coords=self.fixture();ds['bars'][47]['Close']=9.9
        self.assertEqual(candidate(ds,coords,2,1)[0],2)
        ds,coords=self.fixture();coords[1]=(46,'long',10.1,2.)
        self.assertEqual(candidate(ds,coords,2,1)[0],2)
    def test_front_condition_is_explicit_and_does_not_use_later_grades(self):
        g=dict(dl='S',pt='A',lk='B',sf='2nd',ty='A',dn='S');self.assertTrue(front_watch(g))
        g.update(sf='不适用',ty='不适用',dn='不适用');self.assertTrue(front_watch(g))
        g['lk']='A';self.assertFalse(front_watch(g));g['lk']='B';g['dl']='C';self.assertFalse(front_watch(g))
    def test_short_direction_retains_original_clock(self):
        ds,coords=self.fixture();coords=[(c[0],'short',*c[2:]) for c in coords]
        self.assertEqual(candidate(ds,coords,2,1)[0],2)
