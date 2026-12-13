import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core.attention_v5_evidence import extract_attention_evidence
from core.data.attention_calendar import make_hourly_calendar
from scripts.shadow_eval_attention_v5 import controls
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

    def test_exchange_sessions(self):
        calendar = make_hourly_calendar()
        for market, day, expected in [
                ("CN", "2026-10-01", 0), ("CN", "2027-01-05", None),
                ("HK", "2026-12-24", 3), ("US", "2026-11-27", 4),
                ("HK", "2026-12-14", 6), ("US", "2026-12-13", 0),
                ("CN", None, None)]:
            self.assertEqual(calendar(market, date.fromisoformat(day) if day else None), expected)

    def test_security_overlay(self):
        day = date(2026, 12, 14)
        for state, expected in [("suspended", 0), ("unknown", None),
                                ({"status": "partial"}, None),
                                ({"status": "normal", "conflict": True}, None),
                                ({"status": "partial", "active_minutes": 61}, 2)]:
            self.assertEqual(make_hourly_calendar(security_status={day: state})("CN", day), expected)

        def lookup(symbol, target, as_of):
            self.assertEqual((symbol, target, as_of), ("TEST", day, START))
            return "normal"
        self.assertEqual(make_hourly_calendar(symbol="TEST", as_of=START,
                                              security_status=lookup)("CN", day), 4)

    def test_flex_bound(self):
        parent = dict(span=[318, 498], original=dict(upper_rounds=1),
                      comparisons=[dict(upper_rounds=1)])
        receipt = dict(platform_short_window=dict(parents=[parent]))
        report = extract_attention_evidence({}, {"prediction": {"bar": 499}}, native_receipt=receipt)
        self.assertIsNone(report.values()["n"])
        self.assertIsNone(report.values()["clean_pt_rounds"])
        self.assertEqual(report.fields["clean_pt_rounds"].upper_bound, 1)
        self.assertIs(report.values()["waiting_third"], False)
        self.assertIsNone(report.values()["excessive_release"])
        parent["comparisons"][0]["upper_rounds"] = 2
        self.assertIsNone(extract_attention_evidence({}, receipt).values()["waiting_third"])

    def test_bound_span_and_conflict(self):
        rating = dict(selected_dl_span=[10, 59], prediction=dict(entry_sha="x"))
        self.assertEqual(extract_attention_evidence({}, rating).values()["n"], 50)
        self.assertIsNone(extract_attention_evidence({"entry_sha": "y"}, rating).values()["n"])
        rating["dl_result"] = dict(kline_count=49)
        self.assertEqual(extract_attention_evidence({}, rating).fields["n"].reason, "conflict")
        self.assertIsNone(extract_attention_evidence({}, {"prediction": {"bar": 80}}).values()["n"])

    def test_nested_receipt_conflict(self):
        native = dict(input_sha="x", basis=dict(platform_short_window=dict(
            mark=[2, 5, 10, 11], upper_rounds=1)))
        report = extract_attention_evidence({"input_sha": "x"}, {"clean_pt_rounds": 2},
                                            native_receipt=native)
        self.assertEqual(report.provenance["band"], [10, 11])
        self.assertEqual(report.fields["clean_pt_rounds"].reason, "conflict")
        self.assertIsNone(report.values()["waiting_third"])

    def test_shadow_controls(self):
        rows = list(controls())
        self.assertEqual([e["n"] + r["future_14d_hours"] for _, e, r in rows[:2]], [90, 89])
        self.assertEqual([r["horizon"] for _, _, r in rows], ["fortnight", "other"] * 2)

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
