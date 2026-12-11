"""Clip only LK's price-history bounds to its existing body measurement.

The market parent, body span, launch hypothesis and evaluation clock are fixed.
This is not a prelaunch-only predictor: the frozen PT selector still has its
existing confirmation-price and reach features at the evaluation clock.
"""
from contextlib import contextmanager
from unittest.mock import patch
import numpy as np
from .contracts import ModuleResult
from . import lk_market_price as bound
from .pt_reaction_candidates import produce as produce_PT,expanded_pair
from .pt_reaction_numeric import candidate_scope as numeric_scope
from .pt_pool import auto_band


def clip_object(context,observation,price_object,selector):
    if context.parent is not None or context.launch is not None:raise ValueError('No expected parent or launch accepted')
    price_object.validate(context)
    if observation is None or price_object.status!='measured':return price_object
    start,end=observation['span'];parent=price_object.spans['parent'];window=price_object.spans['price_window']
    if start!=parent[0] or end>parent[1]:raise ValueError('Same actual market parent required')
    if window[1]<=end:return price_object
    bounds=[start,end];launch=price_object.facts['launch_hypothesis']
    if end>=launch:raise ValueError('Body must end before unchanged launch hypothesis')
    # expanded_pair retains the existing confirmation-price/reach features.
    # Only the historical bounds passed to its old and added option producers change.
    with numeric_scope():pair,added=expanded_pair(context,bounds,launch)
    if not pair:return ModuleResult('pt',context.key,'lk_clipped_price_history_v1','missing_evidence',dict(reason='empty_body_clipped_price_pool',scope='Old15 fallback; never invent a price band'),{}).validate(context)
    options,unit=pair;index=int(np.argsort(selector.predict([v['x'] for v in options]))[0]);selected=options[index];center=float(selected['center']);prior=auto_band(context.dataset['bars'][start:end+1]);half=float((prior[1]-prior[0])/2)
    facts=dict(selected_center=center,selected_band=[center-half,center+half],selected_coords=selected['coords'],unit=float(unit),launch_hypothesis=launch,old_options=len(options)-len(added),added=added,original_market_parent=list(parent),original_price_window=list(window),price_bounds_clipped_to_body=True,scope='Same market parent left edge and existing LK body cutoff; only price history bounds clipped. Original selector still uses the frozen evaluation clock and confirmation price/reach. Not a certified shoulder or strictly prelaunch predictor.')
    return ModuleResult('pt',context.key,'lk_clipped_price_history_v1','measured',facts,dict(parent=bounds,price_window=bounds,reaction_window=[start,min(end,launch-1)])).validate(context)


def produce(context,observation,selector):
    if len(context.dataset['bars'])!=context.at+1:raise ValueError('Closed market prefix required')
    if observation is None:return bound.measure(context,None,ModuleResult('pt',context.key,'not_required','missing_evidence',{},{}))
    with numeric_scope():original=produce_PT(context,selector)
    clipped=clip_object(context,observation,original,selector)
    return bound.measure(context,observation,clipped)


@contextmanager
def candidate_scope():
    with patch.object(bound,'produce_from_observed',produce):yield
