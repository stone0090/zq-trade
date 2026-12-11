"""One unfitted, pre-candidate structure fact for historical clock retrieval.

This is the raw geometry producer, before supervised PT parent extension. Its
span is a hypothesis, not a teacher-approved DL interval or a DL grade. A
missing main structure is explicit; -1 is a model sentinel, not zero duration.
"""
from .contracts import Context,ModuleResult,digest
from core.teacher_v3_structure import select_structure

FEATURE='pre_candidate_raw_main_bars'


def assess(context):
    if context.parent is not None or context.launch is not None:
        raise ValueError('Expected parent/launch cannot enter raw parent production')
    if context.at<1:raise ValueError('A pre-candidate closed prefix is required')
    prior=Context.freeze(context.dataset,context.at-1,context.side)
    structure=select_structure(dict(dataset=prior.dataset,sha256=digest(prior.dataset)),prior.side)
    main=structure['main'];rear=structure['rear']
    for span in (main,rear):
        if span is not None and not 0<=span[0]<=span[1]<=prior.at:
            raise ValueError('Raw parent escaped the pre-candidate closed prefix')
    length=main[1]-main[0]+1 if main is not None else None
    facts=dict(feature=FEATURE,main_bars=length,value=float(length) if length is not None else -1.,
               measurement_cutoff=context.at-1,input_sha=digest(prior.dataset),
               missing_sentinel=-1.,parent_kind='unfitted_raw_geometry_before_PT_extension',
               scope='No DL grade, no certified shoulder, no candidate candle or later bars')
    return ModuleResult('dl',context.key,FEATURE,'measured' if main is not None else 'missing_evidence',
                        facts,dict(parent=main,rear=rear)).validate(context)
