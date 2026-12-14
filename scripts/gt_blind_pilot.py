"""Offline blind-pilot boundary. The controller must independently verify C's
hourly period and time zone. packet_sha hashes raw packet bytes, never entry_sha.
Validation checks format and cited values, not the merits of a rating.
"""

import hashlib
import json
import math
import re
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path

__all__ = ["render", "validate"]

_DOCS = Path(__file__).resolve().parents[1] / "openspec/changes/prepare-gt-blind-pilot"
_PROMPT_SHA = "a1f3509b6a289fb799caaa17fcca704e1bb49e75f704f6623c0e628c1a17e984"
_MANIFEST_SHA = "f1f51579e1b54fefed3f77e9211caf6a82d2d8308facc81056d8df7ef84aaa64"
_ZONES = {"A": "Asia/Shanghai", "CN": "Asia/Shanghai",
          "HK": "Asia/Hong_Kong", "US": "America/New_York"}
_FIELDS = ("Open", "High", "Low", "Close", "Volume")
_DIMS = ("dl", "pt", "lk", "sf", "ty", "dn")
_TIME = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2}:00")
_MISSING, _NA, _ABSENT = "证据不足", "不适用", "未形成"
_LEVELS = {"S", "A", "B", "C"}
_BASE = _LEVELS | {_MISSING}
_LATE = _BASE | {_ABSENT}


def _require(ok, code):
    if not ok:
        raise ValueError(code)


def _keys(obj, expected, code):
    _require(type(obj) is dict and obj.keys() == set(expected), code)


def _unique(pairs):
    obj = dict(pairs)
    _require(len(obj) == len(pairs), "JSON")
    return obj


def _reject_constant(_):
    raise ValueError("JSON")


def _load(raw):
    _require(type(raw) is bytes, "JSON")
    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=_unique,
                          parse_float=Decimal, parse_constant=_reject_constant)
    except (ValueError, InvalidOperation, RecursionError, OverflowError):
        pass
    raise ValueError("JSON")


def _number(n):
    # Compare decimal values exactly, even when two inputs round to the same float.
    _require(type(n) in (int, Decimal), "NUMBER")
    try:
        approx = float(n)
    except OverflowError:
        approx = math.inf
    _require(math.isfinite(approx) and (approx != 0 or n == 0), "NUMBER")
    return n


def _minute(value):
    _require(type(value) is str and _TIME.fullmatch(value), "TIME")
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        pass
    raise ValueError("TIME")


def _packet(raw, packet_sha, count, end_time, direction, market, period, timezone):
    _require(type(raw) is bytes and type(packet_sha) is str
             and hashlib.sha256(raw).hexdigest() == packet_sha, "HASH")
    anchors = dict(market=market, period=period, timezone=timezone, direction=direction)
    _require(all(type(x) is str for x in (*anchors.values(), end_time))
             and type(count) is int and count > 0
             and _ZONES.get(market) == timezone and period in ("1h", "60m", "60min")
             and direction in ("long", "short"), "LOCK")
    packet = _load(raw)
    _keys(packet, (*anchors, "bars"), "PACKET")
    _require(all(packet[k] == v for k, v in anchors.items()), "LOCK")
    bars = packet["bars"]
    _require(type(bars) is list and len(bars) == count, "COUNT")
    previous = None
    for bar in bars:
        _keys(bar, ("time", *_FIELDS), "BAR")
        current = _minute(bar["time"])
        if previous is not None:
            _require(current > previous and (current.date() != previous.date()
                     or current - previous >= timedelta(minutes=30)), "ORDER")
        previous = current
        op, high, low, close, volume = (_number(bar[k]) for k in _FIELDS)
        _require(0 < low <= min(op, close) <= max(op, close) <= high
                 and volume >= 0, "OHLCV")
    _require(bars[-1]["time"] == end_time, "END")
    return packet


def _normalized(packet):
    # JSON's standard encoder cannot emit Decimal as an unquoted number.
    header = {k: packet[k] for k in ("market", "period", "timezone", "direction")}
    rows = []
    for bar in packet["bars"]:
        fields = [f'"time":{json.dumps(bar["time"])}']
        fields.extend(f'"{k}":{bar[k]}' for k in _FIELDS)
        rows.append("{" + ",".join(fields) + "}")
    return json.dumps(header, separators=(",", ":"))[:-1] + ',"bars":[' + ",".join(rows) + "]}"


def render(packet_json: bytes, *, packet_sha: str, count: int, end_time: str,
           direction: str, market: str, period: str, timezone: str) -> str:
    packet = _packet(packet_json, packet_sha, count, end_time, direction, market, period, timezone)
    try:
        prompt_raw = (_DOCS / "prompt.txt").read_bytes()
        rules_raw = (_DOCS / "rules.md").read_bytes()
        manifest = (_DOCS / "rules.sha256").read_bytes()
        expected = f"{hashlib.sha256(rules_raw).hexdigest()}  rules.md\n".encode("ascii")
        _require(hashlib.sha256(prompt_raw).hexdigest() == _PROMPT_SHA
                 and hashlib.sha256(manifest).hexdigest() == _MANIFEST_SHA
                 and manifest == expected, "DOCS")
        prompt = prompt_raw.decode("utf-8")
        rules = rules_raw.decode("utf-8")
    except (OSError, UnicodeError):
        raise ValueError("DOCS") from None
    parts = {"{{RULES}}": rules, "{{PACKET}}": _normalized(packet)}
    _require(all(prompt.count(key) == 1 for key in parts), "TEMPLATE")
    return re.sub(r"{{RULES}}|{{PACKET}}", lambda m: parts[m[0]], prompt)


def _grades(g):
    _keys(g, _DIMS, "GRADES")
    _require(all(type(v) is str for v in g.values()), "GRADE")
    dl, pt, lk, sf, ty, dn = (g[k] for k in _DIMS)
    _require(dl in {"S", "C", _MISSING} and ((pt in _BASE and lk in _BASE)
             or (dl == "C" and pt == lk == _NA)), "BASE")
    base = (dl, pt, lk)
    if "C" in base:
        valid = sf == ty == dn == _NA
    elif _MISSING in base:
        valid = sf == ty == dn == _MISSING
    elif sf == _MISSING:
        valid = ty == dn == _MISSING
    elif sf == "3rd":
        valid = ty == dn == _NA
    else:
        valid = sf in ("1st", "2nd") and ty in _LATE
        if ty == "C":
            valid = valid and dn == _NA
        elif ty in (_ABSENT, _MISSING):
            valid = valid and dn == ty
        else:
            valid = valid and dn in _LATE
    _require(valid, "DEPENDENCY")


def _reason(reason, numbers):
    _require(type(reason) is str and 1 <= len(reason) <= 180
             and re.fullmatch(r"[一-鿿A-Za-z0-9 ，。；：、！？（）《》“”‘’【】…—–.,:;!?()%％+\-~/=<>≤≥≈×]+", reason)
             and len(re.findall("[一-鿿]", reason)) >= 2 and "待定" not in reason, "REASON")
    # Scan inside Latin text too. Keep malformed numeric forms intact for rejection.
    refs = re.findall(r"[Kk] *(?:[+.-] *)?[0-9]+(?:\.[0-9]+|[eE][+-]?[0-9]+)?", reason)
    _require(refs and set(refs) <= {f"K{n}" for n in numbers}, "REFERENCE")


def validate(packet_json: bytes, answer_json: bytes, *, packet_sha: str,
             count: int, end_time: str, direction: str, market: str,
             period: str, timezone: str) -> dict:
    bars = _packet(packet_json, packet_sha, count, end_time, direction,
                   market, period, timezone)["bars"]
    answer = _load(answer_json)
    _keys(answer, ("grades", "evidence"), "ANSWER")
    grades, evidence = answer["grades"], answer["evidence"]
    _grades(grades)
    _require(grades["dl"] != "S" or len(bars) >= 90, "DLCOUNT")
    _keys(evidence, _DIMS, "EVIDENCE")
    cited, lines = set(), []
    for dim in _DIMS:
        item = evidence[dim]
        _keys(item, ("reason", "facts"), "EVIDENCE")
        facts = item["facts"]
        _require(type(facts) is list and 1 <= len(facts) <= 12, "FACTS")
        numbers, texts = set(), []
        for fact in facts:
            _keys(fact, ("bar", "field", "value"), "FACT")
            n, field = fact["bar"], fact["field"]
            _require(type(n) is int and 1 <= n <= count and field in _FIELDS, "FACT")
            actual = bars[n - 1][field]
            _require(_number(fact["value"]) == actual, "VALUE")
            numbers.add(n)
            texts.append(f"K{n}.{field}={actual}")
        _reason(item["reason"], numbers)
        cited.update(numbers)
        lines.append(f'{dim}: {item["reason"]} [{"; ".join(texts)}]')
    return {"grades": grades, "evidence": {"bar_numbers": sorted(cited),
                                          "reason": "\n".join(lines)}}
