"""Research-only single-factor retained-wick witness trial on the frozen v3 context."""
from dataclasses import replace
from . import research_runtime_v2 as base
from . import research_runtime_v3 as parent
from .pt_retained_witness import review
from evaluate_v3_frozen import analyze,classify,LABELS


def predict(snapshot,bundle,enabled=True,band_mode='range',close_tolerance=0):
    if bundle.variant!=parent.VERSION:raise ValueError('Expected frozen v3 bundle')
    legacy=replace(bundle,variant=base.VERSION);base.validate(snapshot,legacy)
    with parent.context_scope(bundle):
        old=base.predict_before_pt(snapshot,bundle.original,bundle.stop)
        updated,trace=review(snapshot['dataset'],old['bar'],old['direction'],old['grades'],bundle.pt,bundle.stop,enabled,band_mode,close_tolerance)
        horizon=old['research_horizon']
        if old['grades']['sf']!=updated['sf'] and (old['recovered'] or old['horizon_source']=='located_event_to_close'):
            final=analyze(snapshot,'auto');horizon=LABELS[classify(final['grades'],final.get('components'))[0]]
        if updated['pt']=='B' and old['grades']['pt']!='B' and horizon==LABELS['week']:horizon=LABELS['fortnight']
        return {**old,'grades':updated,'research_horizon':horizon,'pt_review':trace,'research_variant':'retained_wick_trial'}
