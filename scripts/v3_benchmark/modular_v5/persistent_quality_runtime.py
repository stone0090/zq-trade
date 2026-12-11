"""Only swap the object-bound feature/head to its36-field experiment version."""
from contextlib import contextmanager
from unittest.mock import patch
from . import bound_quality_runtime as original
from .pt_persistent_quality import assess

context_scope=original.context_scope


@contextmanager
def feature_scope():
    with patch.object(original,'assess',assess):yield


def review(ds,at,side,grades,head,stop,quality_model):
    with feature_scope():return original.review(ds,at,side,grades,head,stop,quality_model,True)


def predict(snapshot,bundle,quality_model,wide=False):
    with feature_scope():r=original.predict(snapshot,bundle,quality_model,True,wide)
    return {**r,'research_variant':'bound36_PT_spacing_quality_trial'+('_wide' if wide else '')}
