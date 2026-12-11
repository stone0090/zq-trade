"""Same recipe14 clock integration, with the signed-availability adapter."""
from .clock_pairwise_runtime import install as prior_install,predict as prior_predict
from .clock_pairwise_mask import PairwiseMaskClockHead


def install(bundle,model):return prior_install(bundle,None if model is None else PairwiseMaskClockHead(model))


def predict(snapshot,bundle,model):
    r=prior_predict(snapshot,bundle,PairwiseMaskClockHead(model))
    return {**r,'research_variant':'modular-within-chart-clock-pairwise18-mask-trial','clock_preference_scope':'Original17 facts with one signed optional-price availability difference in the pair. Native price NaN retained; mean antisymmetric score is not a calibrated event probability.'}
