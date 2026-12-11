"""One factor over wide-seed trial: time grouping in fallback qualification."""
from contextlib import contextmanager
from unittest.mock import patch
from . import parent_wide_seed as fallback
from . import wide_seed_runtime as previous
from .pt_temporal_episodes import tests


@contextmanager
def episode_scope():
    with patch.object(fallback,'completed_tests',tests):yield


@contextmanager
def context_scope(bundle,observer=None):
    with episode_scope(),previous.context_scope(bundle,observer):yield


def predict(snapshot,bundle,observer=None):
    with episode_scope():r=previous.predict(snapshot,bundle,observer)
    return {**r,'research_variant':'wide-seed-relative-time-trial'}
