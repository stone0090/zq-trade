import json
import unittest
from datetime import datetime, timedelta, timezone
from hashlib import sha256

from core.rating_v2 import evaluate_structure


# Open, high, low, close around a symmetric 99..101 band.
CANDLES = {
    "T": (98, 100, 97, 99),
    "D": (97, 98, 90, 90),
    "d": (98, 98.9, 98, 98.5),
    "B": (98, 102, 97, 101.5),
    "W": (98, 101.5, 97, 99),
    "I": (103, 104, 102, 103),
    "R": (103, 104, 97, 98),
    "C": (98, 101, 97, 100.5),
}


def example(pattern="TTdTDTD", direction="long", **changes):
    """Reusable synthetic entry. D is a full retreat, d only leaves the band."""
    bars = []
    for i, key in enumerate(pattern):
        stamp = datetime(2026, 1, 1, tzinfo=timezone.utc) + timedelta(hours=i)
        o, h, low, c = CANDLES[key]
        if direction == "short":
            o, h, low, c = 200 - o, 200 - low, 200 - h, 200 - c
        bars.append(dict(timestamp=stamp.isoformat(), open=o, high=h, low=low,
                         close=c, volume=100))
    end = len(bars) - 1
    frozen = json.dumps(bars, sort_keys=True, separators=(",", ":")).encode()
    request = dict(sample_id="synthetic", frozen_input_digest=sha256(frozen).hexdigest(),
                   timeframe="1h",
                   direction=direction, bars=bars, evaluation_close=bars[end]["timestamp"],
                   parent_window=(0, end), history_end=end,
                   bands=[dict(name="main", lower=99, center=100, upper=101)])
    return {**request, **changes}


class StructureTest(unittest.TestCase):
    def compute(self, request):
        result = evaluate_structure(**request)
        json.dumps(result, allow_nan=False)
        self.assertEqual(result["rating_status"], "not_computed")
        self.assertEqual(result["status"], "computed", result["reason"])
        return result

    def band(self, *args, **kwargs):
        return self.compute(example(*args, **kwargs))["bands"][0]

    def test_mirror_and_independent_bands(self):
        request = example()
        request["bands"].append(dict(name="other", lower=109, center=110, upper=111))
        result = self.compute(request)
        primary, other = result["bands"]
        self.assertEqual(primary, self.band(direction="short"))
        self.assertEqual(primary["round_count"], 2)
        self.assertEqual(primary["rounds"][0]["touches"], [0, 1, 3])
        self.assertEqual(primary["rounds"][1], dict(touches=[5], arrival=5,
                                                    previous_departure=4, departure=6))
        self.assertEqual(other["touches"], [])
        self.assertEqual(result["parent_window"], dict(start=0, end=6, count=7,
                                                       high=100, high_index=0, low=90, low_index=4))

    def test_breach_reset_and_wick(self):
        for direction in ("long", "short"):
            pattern = "BDTDTDWDBDTDWD"
            item = self.band(pattern, direction)
            self.assertEqual(item["body_crossings"], [0, 8])
            self.assertEqual(item["wick_crossings"], [6, 12])
            self.assertEqual(item["confirmed_breaks"][-1], dict(cross=8, departure=9))
            self.assertEqual(item["recovery_count"], 1)
            self.assertEqual(item["recovery_rounds"][0]["arrival"], 10)
            self.assertFalse(item["recovery_sufficient"])
            self.assertTrue(self.band(pattern[:8], direction)["recovery_sufficient"])
            self.assertFalse(self.band(pattern[:9], direction)["recovery_sufficient"])
            self.assertEqual(self.band("TBTD", direction)["round_count"], 0)

    def test_invalid_side_and_close(self):
        for pattern in ("IRTD", "IBD", "CD", "CTD", "WD"):
            item = self.band(pattern)
            self.assertEqual(item["touches"], [])
            self.assertEqual(item["confirmed_breaks"], [])
        self.assertEqual(self.band("TWD")["round_count"], 1)
        self.assertEqual(self.band("TBD")["round_count"], 0)
        self.assertEqual(self.band("IRDTD")["touches"], [3])

    def test_departure_witness_and_shallow_retreat(self):
        for direction in ("long", "short"):
            with self.subTest(direction=direction):
                item = self.band("IRdTD", direction)
                self.assertEqual(item["touches"], [])
                self.assertEqual(item["rounds"], [])
                self.assertEqual(self.band("TTdTDTD", direction)["rounds"][0]["touches"],
                                 [0, 1, 3])
                item = self.band("DTDTD", direction)
                self.assertEqual([r["previous_departure"] for r in item["rounds"]], [0, 2])
                self.assertIs(item["recovery_sufficient"], False)

    def test_gap_break_requires_prior_valid_side(self):
        for direction in ("long", "short"):
            with self.subTest(direction=direction):
                for pattern in ("ID", "IRID", "TRD", "IRdID"):
                    item = self.band(pattern, direction)
                    self.assertEqual(item["gap_breaks"], [])
                    self.assertEqual(item["body_crossings"], [])
                    self.assertEqual(item["confirmed_breaks"], [])
                    self.assertIsNone(item["pending_break"])
                item = self.band("TID", direction)
                self.assertEqual(item["gap_breaks"], [1])
                self.assertEqual(item["body_crossings"], [])
                self.assertEqual(item["confirmed_breaks"], [dict(cross=1, departure=2)])
                self.assertEqual(item["rounds"], [])

    def test_gap_resets_recovery_only_in_history(self):
        for direction in ("long", "short"):
            with self.subTest(direction=direction):
                pattern = "BDTDTDID"
                prior = self.band(pattern, direction, history_end=5)
                self.assertEqual(prior, self.band(pattern[:6], direction))
                self.assertEqual(prior["gap_breaks"], [])
                self.assertIs(prior["recovery_sufficient"], True)
                pending = self.band(pattern, direction, history_end=6)
                self.assertEqual(pending["pending_break"], 6)
                self.assertEqual(pending["recovery_rounds"], [])
                self.assertIs(pending["recovery_sufficient"], False)
                item = self.band(pattern, direction)
                self.assertEqual(item["body_crossings"], [0])
                self.assertEqual(item["gap_breaks"], [6])
                self.assertEqual(item["recovery_count"], 0)
                self.assertIs(item["recovery_sufficient"], False)
                confirmed = self.band(pattern + "D", direction)
                self.assertIsNone(confirmed["pending_break"])
                self.assertEqual(confirmed["confirmed_breaks"][-1]["cross"], 6)
                self.assertIs(confirmed["recovery_sufficient"], False)

    def test_history_and_parent_boundaries(self):
        item = self.band("TTD", history_end=1)
        self.assertEqual(item["pending_touches"], [0, 1])
        self.assertEqual(item["rounds"], [])
        item = self.band("BD", history_end=0)
        self.assertEqual(item["pending_break"], 0)
        self.assertEqual(item["confirmed_breaks"], [])
        item = self.band("ITD", parent_window=(1, 2))
        self.assertEqual(item["departures"][0]["atr"], (3 + 9) / 2)
        self.assertEqual(item["touches"], [1])
        self.assertEqual(self.band("T" * 22 + "D")["round_count"], 1)
        self.assertEqual(self.band("T" * 14 + "D")["departures"][0]["atr"], 48 / 14)

    def test_prefix_and_fixed_entry(self):
        request = example()
        original = self.compute(request)

        def guarded():
            yield from request["bars"]
            raise AssertionError("future read")

        self.assertEqual(original, self.compute(dict(request, bars=guarded())))
        future = dict(timestamp="2026-01-01T07:00:00Z", open=1, low=1,
                      high=1e100, close=1e99, volume=1e90)
        self.assertEqual(original, self.compute(dict(request, bars=request["bars"] + [future])))
        local = dict(request, evaluation_close="2026-01-01T14:00:00+08:00")
        self.assertEqual(original, self.compute(local))
        for change in (dict(history_end=4), dict(parent_window=(1, 6)), dict(direction="short"),
                       dict(bands=[dict(request["bands"][0], upper=102)])):
            with self.subTest(change=change):
                changed = self.compute(dict(request, **change))
                self.assertEqual(changed["prefix_digest"], original["prefix_digest"])
                self.assertNotEqual(changed["entry_digest"], original["entry_digest"])
        request["bars"][0]["volume"] += 1
        changed = self.compute(request)
        for key in ("prefix_digest", "entry_digest"):
            self.assertNotEqual(changed[key], original[key])

    def test_missing_and_invalid(self):
        request = example()
        bars = request["bars"]
        cases = [dict(evaluation_close=None), dict(frozen_input_digest=None),
                 dict(bands=[dict(request["bands"][0], lower=101, upper=99)]),
                 dict(timeframe="1d"), dict(direction="auto"), dict(parent_window=None),
                 dict(parent_window=(-1, 6)), dict(history_end=7), dict(history_end=True),
                 dict(parent_window=(1, 7)), dict(bands=[]), dict(bands=request["bands"] * 2),
                 dict(bands=[dict(request["bands"][0], center=float("nan"))]),
                 dict(evaluation_close="2026-01-01T06:00:00"), dict(bars=bars[:-1]),
                 dict(bars=bars[::-1]), dict(bars=[bars[0]] + bars)]
        for change in (dict(open=0), dict(high=98), dict(volume=float("inf")), dict(low=101), dict(close=float("nan")),
                       dict(timestamp="2026-01-01T00:00:00+08:60"), dict(volume=-1)):
            cases.append(dict(bars=[dict(bars[0], **change)] + bars[1:]))
        for change in cases:
            with self.subTest(change=change):
                result = evaluate_structure(**dict(request, **change))
                json.dumps(result, allow_nan=False)
                self.assertEqual(result["status"], "insufficient_evidence")
                self.assertTrue(result["reason"])
                self.assertEqual(result["bands"], [])

    def test_reader_failure(self):
        def broken():
            raise OSError()
            yield

        self.assertEqual(evaluate_structure(**example(bars=broken()))["status"], "failed")
