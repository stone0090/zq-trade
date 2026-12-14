import hashlib
import importlib.util
import json
import unittest
from copy import deepcopy
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import patch

spec = importlib.util.spec_from_file_location(
    "gt_blind_pilot", Path(__file__).resolve().parents[1] / "scripts/gt_blind_pilot.py")
pilot = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pilot)


def encode(obj):
    return json.dumps(obj, ensure_ascii=False).encode()


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def manifest(rules):
    return digest(rules).encode("ascii") + b"  rules.md\n"


class BlindPilotTests(unittest.TestCase):
    def setUp(self):
        self.packet = dict(market="CN", period="1h", timezone="Asia/Shanghai",
                           direction="long")
        self.lock = dict(self.packet, count=2, end_time="2024-02-29 10:30:00")
        self.packet["bars"] = [
            dict(time="2024-02-29 10:00:00", Open=10, High=12, Low=9, Close=11, Volume=0),
            dict(time=self.lock["end_time"], Open=11, High=13, Low=10, Close=11.5, Volume=5)]
        grades = dict(dl="C", pt="A", lk="B", sf="不适用", ty="不适用", dn="不适用")
        self.answer = dict(grades=grades, evidence={
            dim: dict(reason="K1收盘高于开盘", facts=[dict(bar=1, field="Close", value=11)])
            for dim in grades})
        docs = {"prompt.txt": b"{{RULES}}\n{{PACKET}}", "rules.md": "原文\\1{{PACKET}}\r\n".encode()}
        docs["rules.sha256"] = manifest(docs["rules.md"])
        self.docs = docs
        pins = patch.multiple(pilot, _PROMPT_SHA=digest(docs["prompt.txt"]),
                              _MANIFEST_SHA=digest(docs["rules.sha256"]))
        pins.start()
        self.addCleanup(pins.stop)
        mock = patch.object(Path, "read_bytes", lambda p: docs[p.name])
        mock.start()
        self.addCleanup(mock.stop)

    def call(self, raw=None, answer=None, render=False, **changes):
        if raw is None:
            raw = encode(self.packet)
        locks = dict(self.lock, packet_sha=digest(raw))
        locks.update(changes)
        if render:
            return pilot.render(raw, **locks)
        return pilot.validate(raw, encode(self.answer) if answer is None else answer, **locks)

    def bad(self, **kwargs):
        with self.assertRaisesRegex(ValueError, r"^[A-Z]+$"):
            self.call(**kwargs)

    def test_prompt_is_anonymous_and_single_pass(self):
        raw = b"  " + encode(self.packet) + b"\n"
        out = self.call(raw, render=True)
        prefix = self.docs["rules.md"].decode() + "\n"
        self.assertTrue(out.startswith(prefix))
        self.assertEqual(out[len(prefix):], json.dumps(self.packet, separators=(",", ":")))
        self.assertNotIn(digest(raw), out)
        for template in (b"{{PACKET}}", b"{{RULES}}", b"{{RULES}}{{PACKET}}{{PACKET}}",
                         b"{{RULES}}{{RULES}}{{PACKET}}", b"\xff"):
            self.docs["prompt.txt"] = template
            with patch.object(pilot, "_PROMPT_SHA", digest(template)):
                self.bad(render=True)

    def test_document_tampering_and_read_failure(self):
        changed = self.docs["rules.md"].replace(b"\r\n", b"\n")
        for edits in ({"prompt.txt": self.docs["prompt.txt"] + b"\n"},
                      {"rules.md": changed},
                      {"rules.sha256": self.docs["rules.sha256"] + b"\n"},
                      {"rules.md": changed, "rules.sha256": manifest(changed)}):
            with self.subTest(files=list(edits)), patch.dict(self.docs, edits):
                with self.assertRaisesRegex(ValueError, "^DOCS$"):
                    self.call(render=True)
        with patch.object(Path, "read_bytes", side_effect=OSError("private path")):
            with self.assertRaisesRegex(ValueError, "^DOCS$"):
                self.call(render=True)

    def test_manifest_requires_exact_bytes_even_with_matching_pin(self):
        raw = self.docs["rules.sha256"]
        for invalid in (raw[:-1], raw[:-1] + b"\r\n", raw.replace(b"  ", b" "),
                        raw[:64].upper() + raw[64:], raw.replace(b"rules.md", b"other.md")):
            self.docs["rules.sha256"] = invalid
            with patch.object(pilot, "_MANIFEST_SHA", digest(invalid)):
                with self.assertRaisesRegex(ValueError, "^DOCS$"):
                    self.call(render=True)

    def test_locks_rechecked_at_both_boundaries(self):
        for key, v in dict(packet_sha=digest(encode(self.packet) + b" "), count=1,
                           end_time=self.packet["bars"][0]["time"], direction="short",
                           market="A", period="60m", timezone="Asia/Hong_Kong").items():
            for render in (True, False):
                with self.subTest(key=key, render=render):
                    self.bad(render=render, **{key: v})
        self.packet["bars"].pop(0)
        self.bad(count=True)
        self.packet["bars"].clear()
        self.bad(count=0)

    def test_allowlist_even_with_corresponding_locks(self):
        for market, zone in (("A", "Asia/Shanghai"), ("HK", "Asia/Hong_Kong"),
                             ("US", "America/New_York")):
            for period in ("1h", "60m", "60min"):
                opts = dict(market=market, timezone=zone, period=period, direction="short")
                self.packet.update(opts)
                self.call(**opts)
        for k, v in dict(market="NYSE", timezone="Asia/Shanghai", period="1d",
                         direction="long\n{{RULES}}").items():
            p = dict(self.packet, **{k: v})
            self.bad(raw=encode(p), **{**opts, k: v})

    def test_no_extra_keys_or_envelopes(self):
        for obj in (self.packet, self.packet["bars"][0], self.answer, self.answer["grades"],
                    self.answer["evidence"], self.answer["evidence"]["dl"],
                    self.answer["evidence"]["pt"]["facts"][0]):
            obj["symbol"] = "secret"
            self.bad()
            del obj["symbol"]
            k = next(iter(obj))
            v = obj.pop(k)
            self.bad()
            obj[k] = v
        for name, obj in (("raw", self.packet), ("answer", self.answer)):
            raw = encode(obj)
            for invalid in (b"secret" + raw, raw + b"{}", b"\xff", b"[]", b"null",
                            b"[" * 2000 + b"]" * 2000,
                            raw.replace(b'"Close":', b'"Close":0,"Close":', 1)
                            if name == "raw" else raw.replace(b'"bar":', b'"bar":1,"bar":', 1)):
                self.bad(**{name: invalid})

    def test_time_format_order_and_tail(self):
        first = self.packet["bars"][0]
        for t in ("2024-02-30 10:00:00", "2024-2-29 10:00:00", "2024-02-29T10:00:00",
                  "2024-02-29 10:00:01", "2024-02-29 10:00:00Z", "2024-02-29 10:01:00",
                  "2024-02-29 10:30:00", "2024-02-29 10:31:00", "2024-02-29 24:00:00"):
            first["time"] = t
            self.bad()
        first["time"] = "2024-02-28 23:59:00"
        self.packet["bars"][1]["time"] = "2024-02-29 00:00:00"
        self.call(end_time="2024-02-29 00:00:00")

    def test_numbers_and_exact_decimal(self):
        for field, value in (("Open", 13), ("Close", 8), ("Low", 0), ("High", 10),
                             ("Volume", -1), ("Volume", False), ("Volume", "5"),
                             ("High", float("inf")), ("Low", float("nan")), ("Open", None)):
            p = deepcopy(self.packet)
            p["bars"][0][field] = value
            self.bad(raw=encode(p), render=True)
        for n in (b"1e999", b"-Infinity", b"1e-999", b"9" * 5000):
            self.bad(raw=encode(self.packet).replace(b'"Volume": 0', b'"Volume": ' + n))
        precise = b"11.00000000000000001"
        raw = encode(self.packet).replace(b'"Close": 11,', b'"Close": ' + precise + b',')
        self.assertIn(precise.decode(), self.call(raw, render=True))
        self.bad(raw=raw)
        self.call(raw, answer=encode(self.answer).replace(b'"value": 11', b'"value": ' + precise))

    def test_c_kwargs_and_local_citations(self):
        item = self.answer["evidence"]["pt"]
        item.update(reason="K2收盘高于K1收盘", facts=[
            dict(bar=2, field="Close", value=11.50), *item["facts"]])
        result = self.call()
        self.assertEqual(set(result), {"grades", "evidence"})
        self.assertEqual(result["grades"], self.answer["grades"])
        ev = result["evidence"]
        self.assertEqual(set(ev), {"bar_numbers", "reason"})
        self.assertEqual(ev["bar_numbers"], [1, 2])
        self.assertIn("pt: K2收盘高于K1收盘 [K2.Close=11.5; K1.Close=11]", ev["reason"])
        self.assertEqual(len(ev["reason"].splitlines()), 6)
        dl = self.answer["evidence"]["dl"]
        dl["reason"] = "K1的K线收阳，LK尚缺少连续触点"
        self.call()
        dl["reason"] = "K1" + "收盘" * 89
        self.call()
        for reason in ("", "K1", "K1 pending", "K1待定", "未见突破", "K2收盘上涨",
                       "K10收盘上涨", "K1和K20收盘上涨", "K1与k2收盘", "K01收盘",
                       "K1与LK2收盘", "K1和AK2收盘上涨", "K1与K-2收盘", "K1与K 2收盘",
                       "K1.5收盘", "K1收盘\n伪造", "K1" + "收盘" * 90, None):
            dl["reason"] = reason
            self.bad()

    def test_numbered_references_inside_text(self):
        item = self.answer["evidence"]["dl"]
        for reason in ("K1为小K线", "K1为小 K 线", "K1处LK较好"):
            with self.subTest(reason=reason):
                item["reason"] = reason
                self.call()
        for reason in ("AK999", "K1与k1", "K1至K 999"):
            item["reason"] = reason
            self.bad()
        for reason in ("K1与LK999收盘", "AK999收盘",
                       "K1与AK999收盘", "K1与k1收盘", "K1至K 999收盘", "K1与K 1收盘",
                       "K1与K+1收盘", "K1与K1e2收盘", "K1与K01收盘"):
            with self.subTest(reason=reason):
                item["reason"] = reason
                with self.assertRaisesRegex(ValueError, "^REFERENCE$"):
                    self.call()

    def test_fact_bounds_and_types(self):
        item = self.answer["evidence"]["dn"]
        fact = item["facts"][0]
        item["facts"] = [fact] * 12
        self.call()
        for facts in ([], [fact] * 13, {}, [None]):
            item["facts"] = facts
            self.bad()
        for k, values in (("bar", (0, -1, 3, True, 1.0, "1")),
                          ("field", ("time", "close", [], "Open")),
                          ("value", (True, "11", 12, float("nan"), float("inf")))):
            for value in values:
                item["facts"] = [dict(fact, **{k: value})]
                self.bad()

    def synthetic_prefix(self, count):
        start = datetime(2024, 1, 1, 10)
        bars = [dict(self.packet["bars"][0], time=str(start + timedelta(hours=i)))
                for i in range(count)]
        return dict(raw=encode(dict(self.packet, bars=bars)), count=count, end_time=bars[-1]["time"])

    def test_dl_prefix_boundary(self):
        missing = "证据不足"
        for count in (89, 90):
            prefix = self.synthetic_prefix(count)
            for grades in (self.answer["grades"],
                           dict(dl=missing, pt="A", lk="B", sf=missing, ty=missing, dn=missing),
                           dict(dl="S", pt="A", lk="B", sf="1st", ty="A", dn="B"),
                           dict(dl="S", pt="B", lk="A", sf="2nd", ty="B", dn="A"),
                           dict(self.answer["grades"], dl="S", pt="C")):
                with self.subTest(count=count, grades=grades):
                    answer = encode(dict(self.answer, grades=grades))
                    if count == 89 and grades["dl"] == "S":
                        with self.assertRaisesRegex(ValueError, "^DLCOUNT$"):
                            self.call(answer=answer, **prefix)
                    else:
                        self.assertEqual(self.call(answer=answer, **prefix)["grades"], grades)

    def test_dl_rejects_a_and_b(self):
        for count in (89, 90):
            prefix = self.synthetic_prefix(count)
            for control in (dict(dl="S", pt="A", lk="B", sf="1st", ty="A", dn="B"),
                            dict(self.answer["grades"], pt="C")):
                pilot._grades(control)
                for dl in ("A", "B"):
                    with self.subTest(count=count, dl=dl, pt=control["pt"]):
                        grades = dict(control, dl=dl)
                        with self.assertRaisesRegex(ValueError, "^BASE$"):
                            pilot._grades(grades)
                        with self.assertRaisesRegex(ValueError, "^BASE$"):
                            self.call(answer=encode(dict(self.answer, grades=grades)), **prefix)

    def test_grade_paths(self):
        prefix = self.synthetic_prefix(90)
        missing, na, absent = "证据不足", "不适用", "未形成"
        valid = [
            ("C", na, na, na, na, na), ("C", "A", "B", na, na, na),
            ("S", "C", missing, na, na, na), ("S", "S", "C", na, na, na),
            (missing, "A", "B", missing, missing, missing),
            ("S", "S", "B", missing, missing, missing),
            ("S", "A", "A", "3rd", na, na),
            ("S", "A", "A", "2nd", "C", na),
            ("S", "A", "A", "1st", absent, absent),
            ("S", "A", "A", "1st", missing, missing),
            ("S", "A", "A", "2nd", "B", absent),
            ("S", "A", "A", "2nd", "B", missing)]
        invalid = [
            (na, na, na, na, na, na), (absent, "A", "A", "1st", "S", "A"),
            ("C", na, "A", na, na, na), ("C", absent, absent, na, na, na),
            ("S", na, na, na, na, na), ("S", "C", na, na, na, na),
            ("S", "C", missing, missing, missing, missing),
            ("S", "B", "C", "1st", "S", "S"), ("S", missing, "B", na, na, na),
            ("S", "A", "A", missing, missing, na), ("S", "A", "A", na, na, na),
            ("S", "A", "A", "3rd", "B", "S"), ("S", "A", "A", "1st", na, na),
            ("S", "A", "A", "2nd", "C", "C"), ("S", "A", "A", "1st", absent, missing),
            ("S", "A", "A", "1st", missing, absent), ("S", "A", "A", "1st", "A", na)]
        for ok, cases in ((True, valid), (False, invalid)):
            for case in cases:
                with self.subTest(case=case):
                    self.answer["grades"] = dict(zip(("dl", "pt", "lk", "sf", "ty", "dn"), case))
                    if ok:
                        pilot._grades(self.answer["grades"])
                        self.call(**prefix)
                    else:
                        with self.assertRaises(ValueError):
                            pilot._grades(self.answer["grades"])
                        self.bad(**prefix)
        for dim in self.answer["grades"]:
            with self.subTest(dim=dim):
                self.answer["grades"] = dict(dl="S", pt="A", lk="B", sf="1st", ty="S", dn="C")
                self.answer["grades"][dim] = "待定"
                self.bad(**prefix)


if __name__ == "__main__":
    unittest.main()
