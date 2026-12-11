import math
import unittest
from .parent_recurrence import propose


def bars():
    return [dict(Open=10+math.sin(i/5)*.4,Close=10+math.sin((i+1)/5)*.4,
        High=10.15+max(math.sin(i/5),math.sin((i+1)/5))*.4,
        Low=9.85+min(math.sin(i/5),math.sin((i+1)/5))*.4) for i in range(200)]


class ParentRecurrenceTest(unittest.TestCase):
    def test_prefix_limit_pool_size_and_base_preservation(self):
        a=bars();r=propose(a,180,'long',[90,179]);self.assertLessEqual(len(r),7)
        self.assertEqual(r[0]['span'],[90,179]);self.assertEqual(r,propose(a[:181],180,'long',[90,179]))
        for row in a[181:]:row.update(High=999,Low=-999,Close=999)
        self.assertEqual(r,propose(a,180,'long',[90,179]))

    def test_mirrored_direction_preserves_proposed_boundaries(self):
        a=bars();b=[dict(Open=-r['Open'],Close=-r['Close'],High=-r['Low'],Low=-r['High']) for r in a]
        self.assertEqual(propose(a,180,'long',[90,179]),propose(b,180,'short',[90,179]))
        with self.assertRaises(ValueError):propose(a,180,'long',[90,190])


if __name__=='__main__':unittest.main()
