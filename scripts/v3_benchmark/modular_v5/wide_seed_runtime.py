"""Research-only wide-seed fallback, retaining all accepted fitted heads."""
from contextlib import contextmanager
from unittest.mock import patch
from . import research_runtime_v3 as parent
from . import research_runtime_v4 as current
from .parent_pt_reactions import select as accepted_select
from .parent_wide_seed import select
from core import teacher_v3_runtime as runtime


@contextmanager
def context_scope(bundle,observer=None):
    with parent._scope_lock:
        original=runtime.select_structure;cache={}
        def selection(frozen,side):
            key=frozen['sha256'],side
            if key not in cache:
                raw=original(frozen,side);accepted,old_trace=accepted_select(frozen,side,raw,bundle.pt['selector'])
                new,trace=select(frozen,side,accepted,old_trace,bundle.pt['selector']);cache[key]=new
                if observer:observer(frozen,side,accepted,new,trace)
            return cache[key]
        with patch.object(runtime,'select_structure',selection):yield


def predict(snapshot,bundle,observer=None):
    if bundle.variant!=current.VERSION:raise ValueError('Expected accepted research control')
    # Replace only the research context factory, avoiding nested/double parent
    # extensions while retaining the exact V4 automatic inference assembly.
    with patch.object(parent,'context_scope',lambda b:context_scope(b,observer)):
        r=current.predict(snapshot,bundle)
    return {**r,'research_variant':'wide-seed-outer-context-trial'}
