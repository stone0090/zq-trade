"""Standalone market PT66 observations with explicit parent/pool versions.

Always derive the raw parent directly, then apply the accepted parent producer
at most once. Caller scopes cannot silently extend the parent a second time.
No expected parent, band, launch or grade is accepted.
"""
import numpy as np
from . import research_runtime
from .contracts import ModuleResult,digest
from .parent_pt_reactions import select as extend_parent
from .pt_pool import prepare_expanded,auto_band
from .pt_reaction_candidates import prepare as prepare_reaction
from .pt_reaction_numeric import candidate_scope
from core.teacher_v3_structure import select_structure as raw_structure
from v5_nested_pt_supervision import evidence
from v5_release_eligibility import facts
from v3_entry_events import measure_entry

class PTMarketInput:
    def __init__(self):self.raw={};self.parents={};self.pairs={}
    def produce(self,context,selector,parent_mode='current',pool_mode='numeric'):
        if context.parent is not None or context.launch is not None:raise ValueError('Reference coordinates cannot enter PT input')
        if len(context.dataset['bars'])!=context.at+1:raise ValueError('Exactly closed market prefix required')
        if parent_mode not in ('legacy','current') or pool_mode not in ('expanded','numeric'):raise ValueError('Named frozen parent/pool versions required')
        if context.side!='long':return ModuleResult('pt',context.key,'pt_market_numeric66_v1','missing_evidence',dict(reason='existing_selector_long_only'),{}).validate(context)
        key=context.key;ds=context.dataset;snapshot=dict(dataset=ds,sha256=digest(ds))
        if key not in self.raw:self.raw[key]=raw_structure(snapshot,context.side)
        original=self.raw[key]
        if parent_mode=='current':
            pk=key,id(selector)
            if pk not in self.parents:self.parents[pk]=extend_parent(snapshot,context.side,original,selector)
            structure,trace=self.parents[pk]
        else:structure,trace=original,dict(status='legacy_parent')
        parent=structure['main']
        if parent is None:return ModuleResult('pt',key,'pt_market_numeric66_v1','missing_evidence',dict(reason='missing_market_parent'),{}).validate(context)
        pk=key,tuple(parent),pool_mode
        if pk not in self.pairs:
            if pool_mode=='numeric':
                with candidate_scope():pair=prepare_reaction(ds,f'{context.at}_{context.side}',parent=parent,wick=True)
            else:pair=prepare_expanded(ds,f'{context.at}_{context.side}',parent=parent,wick=True)
            self.pairs[pk]=pair
        pair=self.pairs[pk]
        if not pair:return ModuleResult('pt',key,'pt_market_numeric66_v1','missing_evidence',dict(reason='empty_market_pool'),dict(parent=parent)).validate(context)
        options,unit=pair;vector=evidence(pair,selector)+facts(ds['bars'],context.side);assert len(vector)==66;rank=selector.predict([v['x'] for v in options]);index=int(np.argsort(rank)[0]);chosen=options[index];end=min(parent[1],context.at-1);prior=auto_band(ds['bars'][parent[0]:end+1]);half=float((prior[1]-prior[0])/2);center=float(chosen['center']);launch=len(ds['bars'])-int(measure_entry(ds['bars'],context.side)['proposal_bars'])
        details=dict(vector=list(map(float,vector)),parent_mode=parent_mode,pool_mode=pool_mode,options=len(options),selected_center=center,selected_band=[center-half,center+half],selected_coords=chosen['coords'],unit=float(unit),parent_status=trace['status'],launch_hypothesis=launch,scope='Grade-free exact compatibility66; PT61 removes the same five direct confirmation fields. Remaining inherited market/event features are not certified semantically independent.')
        return ModuleResult('pt',key,'pt_market_numeric66_v1','measured',details,dict(raw_parent=original['main'],parent_hypothesis=parent,price_window=[parent[0],end],reaction_window=[parent[0],min(parent[1],launch-1)])).validate(context)
