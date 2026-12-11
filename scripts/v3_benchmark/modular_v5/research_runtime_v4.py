"""Version-pinned PT witness at the actual selected candidate band, zero extra tolerance.

Dedicated research process only, using the frozen v3 context scope and all
previously fitted source-disjoint heads. No reference fields or case IDs enter.
"""
from dataclasses import replace
from . import research_runtime_v3 as previous
from .retained_trial_runtime import predict as trial_predict

VERSION='modular-pt-candidate-witness-v4'


def load(study,profile):
    return replace(previous.load(study,profile),variant=VERSION)


def predict(snapshot,bundle):
    if bundle.variant!=VERSION:raise ValueError('Wrong version-pinned research bundle')
    result=trial_predict(snapshot,replace(bundle,variant=previous.VERSION),
                         enabled=True,band_mode='candidate',close_tolerance=0)
    return {**result,'research_variant':VERSION}
