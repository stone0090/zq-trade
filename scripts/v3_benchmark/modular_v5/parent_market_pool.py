"""Independent market-only reproduction of the historical parent pool.

Raw structure is called directly to avoid recursion through any trial context
binding. Neither source IDs, expected clocks/windows nor labels are accepted.
"""
from .contracts import Context,ModuleResult,digest
from .parent_pairwise import design
from core.teacher_v3_structure import select_structure as raw_select
from v3_entry_benchmark import features as legacy_features
from v5_parent_trial import parent_candidates
from v5_onset_rank import raw_candidates


class ParentMarketPool:
    def __init__(self):self.cache={}

    def produce(self,context):
        if context.parent is not None or context.launch is not None or len(context.dataset['bars'])!=context.at+1:raise ValueError('Blank exactly closed market context required')
        if context.key in self.cache:return self.cache[context.key]
        if context.at<16:
            return ModuleResult('dl',context.key,'parent_market_pool22_v1','missing_evidence',dict(reason='insufficient_history_for_inherited_pool'),{}).validate(context)
        snapshot=dict(dataset=context.dataset,sha256=digest(context.dataset));raw=raw_select(snapshot,context.side);bars=context.dataset['bars'];_,starts=legacy_features(bars,context.side,raw['main']);existing=parent_candidates(bars,context.side,raw['main'],starts);proposed=raw_candidates(bars,context.side,existing);rows=design(context,[span for span,v in proposed])
        candidates=[dict(span=span,features22=list(map(float,v))) for span,v in rows]
        if not all(0<=a<b<=context.at for a,b in (r['span'] for r in candidates)):raise ValueError('Candidate outside closed market prefix')
        status='measured' if candidates else 'missing_evidence';facts=dict(candidates=candidates,raw_main=raw['main'],raw_rear=raw.get('rear'),scope='Inherited physical proposal pool and22descriptors only. No selected or independent parent, grade, supplied GT window or future data.')
        if not candidates:facts['reason']='no_eligible_inherited_candidates'
        r=ModuleResult('dl',context.key,'parent_market_pool22_v1',status,facts,dict(raw_parent=raw['main'],raw_rear=raw.get('rear'))).validate(context);self.cache[context.key]=r;return r
