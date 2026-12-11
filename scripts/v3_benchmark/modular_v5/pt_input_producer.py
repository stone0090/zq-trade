"""The same market-only PT input producer can serve training and inference.

The caller chooses a source-disjoint selector, never an expected parent, band,
event or grade. The two version switches expose controlled historical ablations.
The selector must also produce the parent hypothesis in the current-parent arm.
"""
import numpy as np
from .contracts import ModuleResult,digest
from .parent_pt_reactions import select
from .pt_pool import prepare_expanded
from . import research_runtime
from evaluate_v3_frozen import analyze
from v5_bound_excursion_replay import prepare
from v5_nested_pt_supervision import evidence
from v5_release_eligibility import facts


class PTInputProducer:
    def __init__(self):
        self._base={};self._parents={};self._pairs={}

    def produce(self,context,selector,parent_mode='current',pool_mode='expanded'):
        if parent_mode not in ('legacy','current') or pool_mode not in ('legacy','expanded'):
            raise ValueError('Use a frozen historical/current producer mode')
        if context.parent is not None or context.launch is not None:
            raise ValueError('Expected parent or launch cannot enter a market-derived PT producer')
        if len(context.dataset['bars'])!=context.at+1 or context.dataset['cutoff']!=context.dataset['bars'][-1]['time']:
            raise ValueError('Exactly closed prefix required')
        if context.side!='long':
            return ModuleResult('pt',context.key,'same_pt_input_producer_v1','missing_evidence',{'reason':'legacy_selector_supports_long_only'},{}).validate(context)
        key=context.key;ds=context.dataset;snapshot=dict(dataset=ds,sha256=digest(ds))
        if key not in self._base:self._base[key]=analyze(snapshot,context.side)['structure']
        original=self._base[key]
        if parent_mode=='current':
            selected_key=key,id(selector)
            if selected_key not in self._parents:self._parents[selected_key]=select(snapshot,context.side,original,selector)
            structure,trace=self._parents[selected_key]
        else:structure,trace=original,{'status':'legacy_parent'}
        parent=structure['main']
        if parent is None:
            return ModuleResult('pt',key,'same_pt_input_producer_v1','missing_evidence',{'reason':'missing_parent'},{}).validate(context)
        pair_key=key,tuple(parent),pool_mode
        if pair_key not in self._pairs:
            fn=prepare_expanded if pool_mode=='expanded' else prepare
            self._pairs[pair_key]=fn(ds,f'{context.at}_{context.side}',parent=parent,wick=True)
        pair=self._pairs[pair_key]
        if not pair:
            return ModuleResult('pt',key,'same_pt_input_producer_v1','missing_evidence',{'reason':'no_candidate_pair'},{'parent':parent}).validate(context)
        opts,unit=pair;vector=evidence(pair,selector)+facts(ds['bars'],context.side)
        assert len(vector)==66
        scores=selector.predict([v['x'] for v in opts]);winner=int(np.argsort(scores)[0])
        return ModuleResult('pt',key,'same_pt_input_producer_v1','measured',dict(vector=list(map(float,vector)),
            parent_mode=parent_mode,pool_mode=pool_mode,options=len(opts),selected_center=float(opts[winner]['center']),
            selected_coords=opts[winner]['coords'],unit=float(unit),parent_status=trace['status']),
            {'legacy_parent':original['main'],'parent_hypothesis':parent,
             'price_evidence_window':[parent[0],min(parent[1],context.at-1)]}).validate(context)
