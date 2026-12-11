import unittest
import numpy as np
from .clock_revision_advance import qualify


class AdvanceRevisionTest(unittest.TestCase):
    def test_final_exception_cannot_override_former_clock(self):
        x=np.zeros((3,16));x[2,1]=1;x[2,3]=-.5;r=qualify({'index':0},{'index':2},x);self.assertEqual(r['index'],0);self.assertFalse(r['apply_revision']);self.assertEqual(r['threshold'],.15)
    def test_nonterminal_and_final_sufficient_advance_keep_revised_choice(self):
        x=np.zeros((3,16));x[2,1]=1;x[2,3]=.15;self.assertEqual(qualify({'index':0},{'index':2},x)['index'],2);x[1,3]=.16;self.assertEqual(qualify({'index':0},{'index':1},x)['index'],1)
