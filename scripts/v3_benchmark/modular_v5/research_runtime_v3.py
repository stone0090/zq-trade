"""Version-pinned parent/PT context research in a dedicated local worker.

Scope legacy analysis calls to the new context producer, preserving all fitted
heads. Use only in an isolated research process: the temporary legacy binding
is process-local, serialized for this API, and always restored on scope exit.
Production source, settings, scan and alert processes are untouched.
"""
from contextlib import contextmanager
from dataclasses import replace
from threading import RLock
from unittest.mock import patch
from . import research_runtime_v2 as previous
from .parent_pt_reactions import select
from core import teacher_v3_runtime as runtime

VERSION='modular-parent-pt-context-v3'
_scope_lock=RLock()


def load(study,profile):
    return replace(previous.load(study,profile),variant=VERSION)


@contextmanager
def context_scope(bundle):
    with _scope_lock:
        original=runtime.select_structure;cache={}
        def selection(frozen,side):
            key=frozen['sha256'],side
            if key not in cache:
                structure=original(frozen,side)
                cache[key]=select(frozen,side,structure,bundle.pt['selector'])[0]
            return cache[key]
        with patch.object(runtime,'select_structure',selection):yield


def predict(snapshot,bundle):
    if bundle.variant!=VERSION:raise ValueError('Wrong version-pinned research bundle')
    legacy=replace(bundle,variant=previous.VERSION)
    previous.validate(snapshot,legacy)
    with context_scope(bundle):result=previous.predict(snapshot,legacy)
    return {**result,'research_variant':VERSION}
