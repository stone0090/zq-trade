"""Two isolated trial arms: episode grouping, then independent proof policy."""
from contextlib import contextmanager
from dataclasses import replace
from unittest.mock import patch
from . import pt_retained_witness as witness
from .pt_episodes import tests
from . import research_runtime_v4 as current
from . import research_runtime_v2 as base
from .research_runtime_v3 import context_scope
from evaluate_v3_frozen import analyze,classify,LABELS


@contextmanager
def episode_scope():
    # Only retained-witness events change. The accepted parent producer and
    # independent old protection have their original bindings and algorithms.
    with patch.object(witness,'measured_tests',tests):yield


def review(ds,at,side,grades,head,stop,promote=False):
    with episode_scope():
        updated,trace=witness.review(ds,at,side,grades,head,stop,enabled=True,band_mode='candidate',close_tolerance=0)
        if not promote or trace.get('old')!='B' or updated['pt']!='B':return updated,trace
        proof=witness.evidence(ds,at,side,head,'candidate',0)
    if not proof:return updated,trace
    # Preserve already blocked downstream results; no unobserved release/TY/DN
    # is manufactured by upgrading PT alone.
    return {**updated,'pt':'A'},{**trace,'new':'A','independent_episode_proposal':proof,
        'policy':'three_retained_close_episodes_without_original_A_requirement'}


def predict(snapshot,bundle,promote=False):
    if bundle.variant!=current.VERSION:raise ValueError('Expected current research recipe')
    base.validate(snapshot,replace(bundle,variant=base.VERSION))
    with context_scope(bundle):
        old=base.predict_before_pt(snapshot,bundle.original,bundle.stop)
        updated,trace=review(snapshot['dataset'],old['bar'],old['direction'],old['grades'],bundle.pt,bundle.stop,promote)
        horizon=old['research_horizon']
        if old['grades']['sf']!=updated['sf'] and (old['recovered'] or old['horizon_source']=='located_event_to_close'):
            final=analyze(snapshot,'auto');horizon=LABELS[classify(final['grades'],final.get('components'))[0]]
        if updated['pt']=='B' and old['grades']['pt']!='B' and horizon==LABELS['week']:horizon=LABELS['fortnight']
    return {**old,'grades':updated,'research_horizon':horizon,'pt_review':trace,
        'research_variant':'pt_close_episode_trial'+('_promote' if promote else '_protection')}
