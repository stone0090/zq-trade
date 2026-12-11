import unittest
from unittest.mock import patch
import numpy as np
from .parent_selection import select


class ParentSelectionTest(unittest.TestCase):
    def run_choice(self,span,confidence):
        structure=dict(main=[10,100],rear=[60,100])
        pool=[([10,100],np.zeros(23)),(span,np.ones(23))]
        with patch('scripts.v3_benchmark.modular_v5.parent_selection.propose',return_value=[]),\
             patch('scripts.v3_benchmark.modular_v5.parent_selection.design',return_value=pool),\
             patch('scripts.v3_benchmark.modular_v5.parent_selection.pick',return_value=(1,confidence)):
            return select([{}]*101,100,'long',structure,object())

    def test_confident_window_cannot_drop_unchanged_rear(self):
        chosen,trace=self.run_choice([70,100],.95)
        self.assertEqual(chosen,[10,100]);self.assertEqual(trace['reason'],'rear_not_contained')

    def test_predeclared_confidence_gate(self):
        self.assertEqual(self.run_choice([5,100],.79)[0],[10,100])
        self.assertEqual(self.run_choice([5,100],.8)[0],[5,100])


if __name__=='__main__':unittest.main()
