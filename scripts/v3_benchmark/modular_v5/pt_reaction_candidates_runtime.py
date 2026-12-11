"""Opt the PT policy into reaction proposals without changing shared parents."""
from contextlib import contextmanager
from unittest.mock import patch
from . import pt_retained_witness
from .pt_reaction_candidates import prepare
from .research_runtime_v8 import predict as original_predict


@contextmanager
def candidate_scope():
    with patch.object(pt_retained_witness,'prepare_expanded',prepare):yield


def predict(snapshot,bundle):
    with candidate_scope():return original_predict(snapshot,bundle)
