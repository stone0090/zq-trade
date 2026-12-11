"""PT rank-head replacement with the accepted parent producer frozen.

The same rank head normally also supplies parent hypotheses. This trial isolates
the PT selector: all context production still uses the original accepted head.
"""
from dataclasses import replace
from . import research_runtime_v4 as current
from . import research_runtime_v2 as base
from .research_runtime_v3 import context_scope
from .pt_retained_witness import review
from evaluate_v3_frozen import analyze,classify,LABELS


def predict(snapshot,bundle,selector):
    if bundle.variant!=current.VERSION:raise ValueError('Expected accepted V5 research control')
    base.validate(snapshot,replace(bundle,variant=base.VERSION))
    with context_scope(bundle):
        old=base.predict_before_pt(snapshot,bundle.original,bundle.stop)
        proposed={**bundle.pt,'selector':selector}
        updated,trace=review(snapshot['dataset'],old['bar'],old['direction'],old['grades'],proposed,bundle.stop,
                             enabled=True,band_mode='candidate',close_tolerance=0)
        horizon=old['research_horizon']
        if old['grades']['sf']!=updated['sf'] and (old['recovered'] or old['horizon_source']=='located_event_to_close'):
            final=analyze(snapshot,'auto');horizon=LABELS[classify(final['grades'],final.get('components'))[0]]
        if updated['pt']=='B' and old['grades']['pt']!='B' and horizon==LABELS['week']:horizon=LABELS['fortnight']
    return {**old,'grades':updated,'research_horizon':horizon,'pt_review':trace,
            'research_variant':'isolated-expanded-training-pool-pt-selector-trial',
            'context_variant':bundle.variant}
