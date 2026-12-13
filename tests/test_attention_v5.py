import unittest
from datetime import date

from core.attention_v5 import classify_attention_v5, estimate_future_hourly_bars

START = date(2026, 12, 13)


def normal(market, day):
    return 0 if day.weekday() >= 5 else {"CN": 4, "HK": 6, "US": 7}[market]


class AttentionTest(unittest.TestCase):
    def check(self, expected="other", calendar=normal, **changes):
        evidence = dict(market="CN", cutoff_dt=START, n=50, clean_pt_rounds=2,
                        dl_grade="C", lk_grade="B", sf_grade="1st", excessive_release=False)
        result = classify_attention_v5({**evidence, **changes}, calendar)
        self.assertEqual(result["horizon"], expected)
        self.assertIs(result["trade_eligible"], False)
        self.assertIs(result["notification_eligible"], False)
        return result["insufficient_evidence"]

    def test_bounds(self):
        self.check(n=49, market="US")
        self.check("fortnight", n=50)
        self.check("fortnight", n=89)
        self.check(n=90)

    def test_calendar(self):
        for market, full in (("CN", 4), ("HK", 6), ("US", 7)):
            def calendar(m, day):
                if day.day in (14, 15, 16, 17, 18):  # holiday and suspension
                    return 0
                return full // 2 if day.day == 21 else normal(m, day)
            total = 4 * full + full // 2
            self.assertEqual(estimate_future_hourly_bars(market, START, calendar), total)
            self.check("fortnight", calendar, market=market, n=90-total)
            self.check(calendar=calendar, market=market, n=89-total)

    def test_mature(self):
        base = dict(n=100, dl_grade="S", pt_grade="C", structure_broken=False, waiting_third=True)
        self.check("fortnight", **base)
        for change in (dict(clean_pt_rounds=1), dict(structure_broken=True),
                       dict(waiting_third=False), dict(lk_grade="C"), dict(sf_grade="3rd")):
            self.check(**{**base, **change})

    def test_guards(self):
        self.check(lk_grade="C")
        self.check(sf_grade="3rd")
        self.check(excessive_release=True)
        self.assertTrue(self.check(calendar=None))
        self.assertTrue(self.check(calendar=lambda m, d: None))
        self.assertTrue(self.check(clean_pt_rounds=None))
        self.assertTrue(self.check(excessive_release=None))

    def test_standard(self):
        for expected, lk, ty in (("soon", "A", "A"), ("week", "A", "B"), ("fortnight", "B", "A")):
            self.check(expected, None, dl_grade="S", pt_grade="A", lk_grade=lk, ty_grade=ty)


if __name__ == "__main__":
    unittest.main()
