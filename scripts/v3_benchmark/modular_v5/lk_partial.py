"""Retain independent post-head facts when a local pullback is unobserved.

The six unobserved local measurements have an explicit mask. Their vector slots
are zero placeholders, not assertions of zero giveback or a valid shoulder.
"""
from contextlib import contextmanager
from unittest.mock import patch
from .contracts import Context,digest
from .lk_observation import measure
from .lk_posthead import enrich,EXTRA
from .lk_saved_candidate import FIELDS,pick,FixedGrade
from core import teacher_v3_runtime as runtime
from v3_entry_events import measure_entry
import v5_joint_replay as joint

FEATURES=(*FIELDS,*EXTRA,'local_pullback_present')


def partial(context):
    r=measure(context)
    if r.status!='measured':return None
    local=r.facts['legacy_local_pullback'];present=local['status']=='measured'
    if present:
        obs={k:local[k] for k in ('span','head','peak','low','facts')}
    else:
        obs=dict(span=list(context.parent),head=r.facts['global_head']['bar'],
                 facts=dict.fromkeys(FIELDS,0.))
    enriched=enrich(obs,context.dataset['bars'],context.side)
    return {**enriched,'facts':{**enriched['facts'],'local_pullback_present':float(present)},
        'observed_fields':list(FIELDS)+list(EXTRA) if present else list(EXTRA),
        'unobserved_fields':[] if present else list(FIELDS),
        'local_status':local['status'],'local_missing_reason':local.get('reason'),
        'shoulder_coordinates':'not_inferred'}


def legacy_cutoff(context):
    """Compatibility adapter; caller can audit the heuristic launch separately."""
    launch=len(context.dataset['bars'])-int(measure_entry(context.dataset['bars'],context.side)['proposal_bars'])
    parent=None if context.parent is None else [context.parent[0],min(context.parent[1],launch-1)]
    if parent and parent[1]<parent[0]:parent=None
    return Context.freeze(context.dataset,context.at,context.side,parent,launch)


def observe(ds,at,side):
    ctx=Context.freeze(ds,at,side)
    parent=runtime.select_structure(dict(dataset=ctx.dataset,sha256=digest(ctx.dataset)),side)['main']
    return partial(legacy_cutoff(Context.freeze(ds,at,side,parent)))


@contextmanager
def candidate_scope(head):
    original_features=joint.case_features;original_score=joint.score_entry
    def features(ds,at,side,keys):
        r=original_features(ds,at,side,keys);r['partial_LK_observation']=observe(ds,at,side);return r
    def score(record,bundle,dl_override=None):
        old=original_score(record,bundle,dl_override);new=pick(head,record['partial_LK_observation'],old['lk'])
        if new==old['lk']:return old
        updated={**bundle,'grades':{**bundle['grades'],'lk':FixedGrade(new)}}
        return original_score(record,updated,dl_override)
    with patch.object(joint,'case_features',features),patch.object(joint,'score_entry',score):yield
