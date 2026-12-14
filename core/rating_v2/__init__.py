"""Fixed-window hourly structure evidence. No rating or data access."""

from hashlib import sha256
import json

from .inputs import MissingEvidence, read_prefix, validate_entry
from .replay import replay, window_profile


def _digest(value):
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return sha256(encoded.encode()).hexdigest()


def evaluate_structure(*, sample_id=None, frozen_input_digest=None, timeframe=None,
                       evaluation_close=None, direction=None, bars=None,
                       parent_window=None, history_end=None, bands=None):
    """Use timeframe='1h', long/short, ISO close times and zero-based inclusive indices.

    bars yields mappings with timestamp, open, high, low, close, volume.
    parent_window is (start, end). history_end is the last pre-warmup index.
    bands contains mappings with name, lower, center, upper.
    """
    result = dict(source="core.rating_v2.structure", version="1.0.0",
                  rating_status="not_computed", prefix_digest=None, entry_digest=None,
                  parent_window=None, bands=[])
    for key, value in dict(sample_id=sample_id, frozen_input_digest=frozen_input_digest,
                           timeframe=timeframe, evaluation_close=evaluation_close,
                           direction=direction).items():
        result[key] = value if isinstance(value, str) else None
    try:
        prefix = read_prefix(result, bars)
        result["prefix_digest"] = _digest(prefix)
        start, end, candidates = validate_entry(parent_window, history_end, bands, len(prefix))
        result["history_end"] = history_end
        result["entry_digest"] = _digest(dict(result, parent_window=[start, end], bands=candidates))
        profile, atr = window_profile(prefix, start, end)
        evidence = [replay(prefix, start, history_end, atr, band, direction)
                    for band in candidates]
        return dict(result, status="computed", reason=None, parent_window=profile, bands=evidence)
    except MissingEvidence as exc:
        return dict(result, status="insufficient_evidence", reason=str(exc))
    except Exception as exc:
        return dict(result, status="failed", reason=type(exc).__name__)
