"""Market-only current parent plus the frozen14 LK observation schema.

No reference parent, launch, grade, or case ID is accepted. The only fitted
upstream input is the PT selector used by the accepted parent producer. A
missing main parent or incomplete legacy pullback remains explicit.
"""
from .contracts import Context,ModuleResult,digest
from .facts import plain
from .parent_pt_reactions import select as select_parent
from .lk_saved_candidate import bound_measure,FIELDS
from .lk_posthead import enrich,EXTRA
from core import teacher_v3_runtime as runtime

VERSION='lk_current_market_parent_observation14_v1'


class LKInputProducer:
    def __init__(self,kernel):self.kernel=kernel

    def produce(self,context,selector):
        if context.parent is not None or context.launch is not None:raise ValueError('Expected bounds cannot enter the market-only LK producer')
        frozen=dict(dataset=context.dataset,sha256=digest(context.dataset))
        original=runtime.select_structure(frozen,context.side);structure,trace=select_parent(frozen,context.side,original,selector)
        parent=structure['main'];bounded=Context.freeze(context.dataset,context.at,context.side,parent)
        observed=enrich(bound_measure(bounded,self.kernel),bounded.dataset['bars'],bounded.side)
        facts=plain(dict(parent_status=trace['status'],parent_trace=trace,observation=observed))
        spans=dict(parent_hypothesis=parent,rear_hypothesis=structure['rear'],measurement=observed['span'] if observed else None)
        if observed:
            assert tuple(observed['facts'])==(*FIELDS,*EXTRA);facts['vector']=list(observed['facts'].values());status='measured'
        else:
            facts['reason']='missing_main_parent' if parent is None else 'legacy_local_pullback_unobserved';status='missing_evidence'
        return ModuleResult('lk',context.key,VERSION,status,facts,spans).validate(context)
