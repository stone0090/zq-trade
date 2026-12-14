"""Validate and canonicalize only the requested frozen prefix."""

from collections.abc import Mapping
from datetime import datetime, timezone
from sys import float_info
import re


class MissingEvidence(ValueError):
    pass


def require(condition, reason):
    if not condition:
        raise MissingEvidence(reason)


def timestamp(value):
    require(isinstance(value, str) and re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}(:[0-9]{2}(\.[0-9]{1,6})?)?"
        r"(Z|[+-]([01][0-9]|2[0-3]):[0-5][0-9])", value), "invalid_timestamp")
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)
    except (ValueError, OverflowError):
        raise MissingEvidence("invalid_timestamp") from None


def numbers(record, fields):
    require(isinstance(record, Mapping), "invalid_record")
    values = {}
    for field in fields:
        value = record.get(field)
        require(type(value) in (int, float) and 0 <= value <= float_info.max,
                f"invalid_{field}")
        values[field] = float(value)
    return values


def read_prefix(entry, bars):
    for key in ("sample_id", "frozen_input_digest"):
        require(entry[key] and entry[key].strip(), f"missing_{key}")
    require(entry["timeframe"] == "1h", "hourly_required")
    require(entry["direction"] in ("long", "short"), "invalid_direction")
    target = timestamp(entry["evaluation_close"])
    require(bars is not None, "missing_bars")
    prefix = []
    previous = None
    for raw in bars:
        require(isinstance(raw, Mapping), "invalid_bar")
        current = timestamp(raw.get("timestamp"))
        require(previous is None or current > previous, "unordered_timestamp")
        require(current <= target, "evaluation_close_missing")
        bar = numbers(raw, ("open", "high", "low", "close", "volume"))
        require(0 < bar["low"] <= min(bar["open"], bar["close"])
                and max(bar["open"], bar["close"]) <= bar["high"], "invalid_ohlc")
        prefix.append(dict(bar, timestamp=current.isoformat()))
        if current == target:
            entry["evaluation_close"] = current.isoformat()
            return prefix
        previous = current
    raise MissingEvidence("evaluation_close_missing")


def validate_entry(window, cutoff, bands, size):
    require(isinstance(window, (list, tuple)) and len(window) == 2, "invalid_parent_window")
    start, end = window
    require(all(type(i) is int for i in (start, end, cutoff))
            and 0 <= start <= cutoff <= end < size, "invalid_coordinates")
    require(isinstance(bands, (list, tuple)) and bands, "missing_bands")
    names = set()
    candidates = []
    for raw in bands:
        prices = numbers(raw, ("lower", "center", "upper"))
        name = raw.get("name")
        require(isinstance(name, str) and name.strip(), "missing_band_name")
        name = name.strip()
        require(name not in names, "duplicate_band_name")
        names.add(name)
        require(0 < prices["lower"] < prices["center"] < prices["upper"], "invalid_band")
        candidates.append(dict(name=name, **prices))
    return start, end, candidates
