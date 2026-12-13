"""Preserve a long range when the real launch crosses an independently tested outer level."""
from statistics import median

from band_paths import catalog
from market_events_v11 import DEPENDENCIES as SHARED
from market_events_v11 import accept, choose, short_evidence as assess_layer

DEPENDENCIES=(*SHARED,'market_events_v11.py')


def short_evidence(bars,at,side):
    assessment=assess_layer(bars,at,side)
    if not assessment:
        return {}
    unit=median(b['High']-b['Low'] for b in bars[at-32:at])
    sign=1 if side=='long' else -1
    band=catalog(bars,at,side)
    outer=max((max(sign*q for q in prices) for prices,touches,_ in band if touches[0]<=at-90),
              default=float('-inf'))
    recent=min((max(sign*q for q in prices) for prices,touches,_ in band if touches[0]>at-90),
               default=float('inf'))
    if outer>recent+unit:
        return {}
    return assessment
