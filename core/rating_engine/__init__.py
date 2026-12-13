"""Frozen hourly rating engine."""
__all__ = ["RatingEngineConfig", "RELEASE_SHA", "build_runtime", "evaluate_market", "main"]


def __getattr__(name):
    # Sealing a checkout must work before its active release record exists.
    if name in ("RatingEngineConfig", "RELEASE_SHA"):
        from . import config
        return getattr(config, name)
    if name in ("build_runtime", "evaluate_market", "main"):
        from . import pipeline
        return getattr(pipeline, name)
    raise AttributeError(name)
