import unittest
from .contracts import Context
from .entry_assessment import validate


class EntryAssessmentTest(unittest.TestCase):
    def dataset(self):
        return dict(symbol='TEST',bars=[dict(time=str(i),Open=10.,High=11.,Low=9.,Close=10.) for i in range(12)])

    def test_expected_structure_and_launch_cannot_enter(self):
        for ctx in (Context.freeze(self.dataset(),11,'long',(0,10)),
                    Context.freeze(self.dataset(),11,'long',launch=11)):
            with self.assertRaises(ValueError):validate(ctx)

    def test_untrimmed_future_is_rejected(self):
        ctx=Context.freeze(self.dataset(),10,'long');ctx.dataset['bars'].append(self.dataset()['bars'][11])
        with self.assertRaises(ValueError):validate(ctx)
