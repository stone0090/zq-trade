"""Change only recipe14's17-column clock head; all downstream models retained."""
from dataclasses import replace
from .clock_pairwise import PairwiseClockHead
from .clock_cohort_coverage import install_clocks
from .research_runtime_v14 import predict as original_predict


def install(bundle,model):
    if model is None:return bundle
    head=model if isinstance(model,PairwiseClockHead) else PairwiseClockHead(model);b13=bundle.previous;b12=install_clocks(b13.previous,head17=head)
    return replace(bundle,previous=replace(b13,previous=b12))


def predict(snapshot,bundle,model):
    r=original_predict(snapshot,install(bundle,model))
    return {**r,'source_research_variant':r.get('research_variant'),'research_variant':'modular-within-chart-clock-pairwise17-trial','clock_preference_scope':'Mean antisymmetric17fact preference, not calibrated event probability. Original observed-fact gate and16fallback retained.'}
