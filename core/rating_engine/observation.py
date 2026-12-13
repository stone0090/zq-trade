"""Observe facts on the original evaluation methods inside one replay."""
from contextlib import ExitStack, contextmanager
from contextvars import ContextVar
from functools import wraps
from unittest.mock import patch

from scripts.v3_benchmark.modular_v5.contracts import digest

_active = ContextVar('rating_observer', default=None)
_market_runtime = None


class RatingObserver:
    def __init__(self, *, market_candidate, on_legacy_rating):
        self.market_candidate = market_candidate
        self.on_legacy_rating = on_legacy_rating
        self.records = []
        self.facts = None
        self.stack = ExitStack()

    def bind(self, runtime, old_market, joint, contours):
        original_natural = old_market.natural

        @wraps(joint.case_features)
        def features(*args, **kwargs):
            row = features.__wrapped__(*args, **kwargs)
            if self.facts is not None and (row.get('ty') or {}).get('span') is not None:
                self.facts.setdefault(row['sha'], {})['ty'] = row['ty']['span']
            return row

        @wraps(contours.assess)
        def assess(owner, ctx, obs):
            vote = assess.__wrapped__(owner, ctx, obs)
            if self.facts is not None and obs and obs.get('span') is not None:
                self.facts.setdefault(digest(ctx.dataset), {})['lk'] = obs['span']
            return vote

        @wraps(original_natural)
        def natural(owner, *args, **kwargs):
            previous = self.facts
            self.facts = {}
            try:
                result = original_natural(owner, *args, **kwargs)
                self.records.append((owner, result, self.facts.get(result['entry_sha'], {})))
                return result
            finally:
                self.facts = previous

        self.stack.enter_context(patch.object(joint, 'case_features', features))
        self.stack.enter_context(patch.object(contours, 'assess', assess))
        self.stack.enter_context(patch.object(old_market, 'natural', natural))
        # The current release uses MarketRuntime.rate's native globals.
        if self.market_candidate:
            return

        original_rate = runtime.rate

        @wraps(original_rate)
        def rate(owner, *args, **kwargs):
            prediction, ballots = original_rate(owner, *args, **kwargs)
            self.on_legacy_rating(prediction, self.matching(prediction, owner=owner.engine.engine))
            return prediction, ballots

        self.stack.enter_context(patch.object(runtime, 'rate', rate))

    def matching(self, prediction, *, owner=None):
        return [(raw, facts) for source, raw, facts in self.records
                if (owner is None or source is owner)
                and raw['entry_sha'] == prediction['entry_sha']
                and raw['grades'] == prediction['grades']]


def register_market_runtime(runtime, old_market, joint, contours):
    global _market_runtime
    _market_runtime = (runtime, old_market, joint, contours)
    observer = _active.get()
    if observer is not None:
        observer.bind(*_market_runtime)


@contextmanager
def observe_rating(*, market_candidate, on_legacy_rating=None):
    observer = RatingObserver(market_candidate=market_candidate, on_legacy_rating=on_legacy_rating)
    token = _active.set(observer)
    try:
        with observer.stack:
            if _market_runtime is not None:
                observer.bind(*_market_runtime)
            yield observer
    finally:
        _active.reset(token)
