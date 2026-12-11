import unittest
from .contracts import Context
from .onset import locate
from .dn import measure


def dataset():
    return dict(symbol='TEST',bars=[dict(time=str(i),Open=10.,High=10.1,Low=9.9,Close=10.) for i in range(10)])


class TemporalTest(unittest.TestCase):
    def test_gap_is_separate_and_opposite_bar_is_not_launch(self):
        ds=dataset();ds['bars'][5].update(Open=10.3,High=10.3,Low=9.9,Close=10.)
        ds['bars'][6].update(Open=11.,High=11.5,Low=11.,Close=11.4)
        c=Context.freeze(ds,6,'long')
        r=locate(c,[0,4]);self.assertEqual((r['launch'],r['gap']),(6,[5]))
        facts=measure(c,[0,4],6).facts
        self.assertAlmostEqual(facts['bodies'][0],.4)
        self.assertAlmostEqual(facts['gaps'][0],1.)

    def test_four_bar_launch_is_not_silently_reset_to_three(self):
        ds=dataset()
        for i in range(5,9):ds['bars'][i].update(Open=10.+.2*(i-5),Close=10.+.2*(i-4),High=11.,Low=9.9)
        c=Context.freeze(ds,8,'long');r=locate(c,[0,4])
        self.assertEqual(r['launch'],5);self.assertFalse(r['within_three'])
        self.assertEqual(measure(c,[0,4],5).facts['confirmation_length'],4)

    def test_ongoing_ty_waits_without_inventing_a_launch(self):
        c=Context.freeze(dataset(),5,'long')
        self.assertEqual(locate(c,[1,5])['status'],'missing_evidence')
        self.assertIsNone(locate(c,[1,5])['launch'])

    def test_long_short_price_mirror_preserves_facts(self):
        ds=dataset();ds['bars'][5].update(Open=10.,Close=10.5,High=10.6,Low=9.9)
        ds['bars'][6].update(Open=10.8,Close=11.,High=11.2,Low=10.7)
        short=dataset()
        short['bars']=[dict(time=b['time'],Open=30-b['Open'],Close=30-b['Close'],High=30-b['Low'],Low=30-b['High']) for b in ds['bars']]
        a=Context.freeze(ds,6,'long');b=Context.freeze(short,6,'short')
        self.assertEqual(locate(a,[0,4])['launch'],locate(b,[0,4])['launch'])
        x=measure(a,[0,4],5).facts;y=measure(b,[0,4],5).facts
        for key in ('body_sum','body_strength','end_retrace','terminal_wick'):
            self.assertAlmostEqual(x[key],y[key])

    def test_future_and_overlapping_TY_cannot_change_or_contaminate_facts(self):
        ds=dataset();ds['bars'][5].update(Close=10.5,High=10.5)
        c=Context.freeze(ds,5,'long');before=measure(c,[0,4],5).facts
        ds['bars'][6].update(Close=999.)
        self.assertEqual(before,measure(Context.freeze(ds,5,'long'),[0,4],5).facts)
        with self.assertRaises(ValueError):measure(c,[0,5],5)


if __name__=='__main__':unittest.main()
