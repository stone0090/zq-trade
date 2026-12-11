"""Market-only PT inputs in a common directional price coordinate system.

Long calls the frozen producer unchanged. Short keeps its original market
parent and normalizes only price measurements: (O,H,L,C)->(-O,-L,-H,-C).
Signed prices are internal measurements, never a replacement market snapshot.
"""
import numpy as np
from .contracts import ModuleResult,digest
from .pt_input_producer import PTInputProducer
from .pt import normalize
from .pt_pool import prepare_expanded
from .parent_pt_reactions import select
from evaluate_v3_frozen import analyze
from v5_bound_excursion_replay import prepare
from v5_nested_pt_supervision import evidence
from v5_release_eligibility import facts
from v5_band_diagnostic import auto_band

VERSION='pt_signed_short_input_v1'


def validate(context,parent_mode,pool_mode):
    if parent_mode not in ('legacy','current') or pool_mode not in ('legacy','expanded'):
        raise ValueError('Frozen producer mode required')
    if context.parent is not None or context.launch is not None:
        raise ValueError('Expected parent/launch cannot enter the market producer')
    if context.side not in ('long','short'):raise ValueError('Explicit direction required')
    if len(context.dataset['bars'])!=context.at+1 or context.dataset['cutoff']!=context.dataset['bars'][-1]['time']:
        raise ValueError('Exactly closed prefix required')


class SignedPTInputProducer:
    def __init__(self):
        self.original=PTInputProducer();self._base={};self._pairs={}

    def produce(self,context,selector,parent_mode='current',pool_mode='expanded'):
        validate(context,parent_mode,pool_mode)
        if context.side=='long':
            return self.original.produce(context,selector,parent_mode,pool_mode)
        key=context.key;ds=context.dataset;snapshot=dict(dataset=ds,sha256=digest(ds))
        if key not in self._base:self._base[key]=analyze(snapshot,'short')['structure']
        original=self._base[key]
        if parent_mode=='current':structure,trace=select(snapshot,'short',original,selector)
        else:structure,trace=original,dict(status='legacy_parent')
        # Short parent extension is not introduced by this input bridge.
        assert structure['main']==original['main']
        parent=structure['main']
        if parent is None:
            return ModuleResult('pt',key,VERSION,'missing_evidence',dict(reason='missing_parent'),{}).validate(context)
        signed={**ds,'bars':normalize(ds['bars'],'short')};pair_key=key,tuple(parent),pool_mode
        if pair_key not in self._pairs:
            fn=prepare_expanded if pool_mode=='expanded' else prepare
            self._pairs[pair_key]=fn(signed,f'{context.at}_long',parent=parent,wick=True)
        pair=self._pairs[pair_key]
        if not pair:
            return ModuleResult('pt',key,VERSION,'missing_evidence',dict(reason='no_candidate_pair'),dict(parent=parent)).validate(context)
        opts,unit=pair;vector=evidence(pair,selector)+facts(ds['bars'],'short')
        assert len(vector)==66 and np.isfinite(vector).all()
        i=int(np.argsort(selector.predict([o['x'] for o in opts]))[0]);chosen=opts[i]
        end=min(parent[1],context.at-1)
        assert all(parent[0]<=j<=end for j in chosen['coords'])
        prior=auto_band(signed['bars'][parent[0]:end+1]);half=(prior[1]-prior[0])/2;center=float(chosen['center'])
        band=[-center-half,-center+half]
        return ModuleResult('pt',key,VERSION,'measured',dict(vector=list(map(float,vector)),
            parent_mode=parent_mode,pool_mode=pool_mode,options=len(opts),selected_center=-center,
            selected_band=list(map(float,band)),selected_coords=list(map(int,chosen['coords'])),unit=float(unit),
            parent_status=trace['status'],input_sha=snapshot['sha256'],signed_measurement_sha=digest(signed),
            signed_center=center,coordinate_system='directional_signed_prices_internal_only',
            scope='Selected market hypothesis, not a certified PT grade or test count'),
            dict(legacy_parent=original['main'],parent_hypothesis=parent,
                 price_evidence_window=[parent[0],end])).validate(context)
