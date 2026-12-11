"""Compute on v2 frozen bars and selected events only; no fetch or decisions."""
from .geometry import bind,validate
from .input import bound_annotation
from .contract import VERSION,branch_contracts

def evaluate(payload):
    raw=payload.get('event_evidence')
    base={'version':VERSION,'semantic_decision':'UNKNOWN','policy':'unknown',
          'quality_verified':False,'notification_eligible':False,
          'automatic_pattern_recognition':False,'full_branch_engine_supported':False,
          'contract':branch_contracts(),'facts':{},'issues':[],
          'failure_scope':'supplied_event_annotation_consistency_only_not_teacher_trade_or_instrument_veto'}
    if raw is None:return base|{'code_validation':'unknown','semantic_pending':['missing_explicit_event_evidence','missing_key_level','teacher_rule_source_review','common_key_location_PT_semantic_review']}
    annotation=bound_annotation(raw,mode=payload['strategy_mode'],direction=payload['direction'],branch=payload['branch'],source_sha=payload['source_input_sha256'])
    public=payload['source_verification_input']
    # The source bars are already frozen and qualified separately. Geometry is
    # capped at the last included bar, never at a caller-supplied later cutoff.
    inp=bind({'task_id':payload['task_id'],'mode':annotation['mode'],'direction':annotation['direction'],
              'branch':annotation['branch'],'instrument_type':annotation['instrument_type'],
              'origin':annotation['origin'],'bars':public['bars'],
              'cutoff':public['bars'][-1]['source_time'],'level':annotation.get('level'),
              'events':annotation['events'],'rule_refs':annotation['rule_refs'],
              'release_phase':annotation.get('release_phase')})
    result=validate(inp)
    return base|result|{'contract':branch_contracts(),'geometry_input_sha256':inp['input_sha256'],
                       'source_input_sha256':payload['source_input_sha256'],
                       'annotation_sha256':payload['event_evidence_sha256'],
                       'automatic_pattern_recognition':False,'full_branch_engine_supported':False}


def evaluate_parent(payload):
    """Separate standard event facts on the same frozen parent dataset.

    The selected research exception branch is a caller annotation, not a change
    to the original queued production profile. Parent grading is never altered.
    """
    value=payload.get('parent_event_evidence')
    if value is None:return {'version':VERSION,'mode':'standard','code_validation':'unknown',
                             'facts':{},'semantic_pending':['missing_standard_parent_event_evidence'],
                             'semantic_decision':'UNKNOWN','quality_verified':False,'notification_eligible':False}
    selected={**payload,'strategy_mode':'standard','direction':value['direction'],
              'branch':value['branch'],'event_evidence':value,
              'event_evidence_sha256':payload['parent_event_evidence_sha256']}
    result=evaluate(selected)
    result.update(mode='standard',parent_task_id=payload.get('parent_task_id'),
                  parent_source_context=payload.get('parent_scope_context'),
                  selected_research_branch=value['branch'],parent_decision_altered=False)
    context=payload.get('parent_scope_context')
    if not context:result['semantic_pending'].append('parent_scope_context_missing')
    elif context.get('mode')!='standard' or context.get('direction')!=value['direction']:
        result['code_validation']='unknown';result['semantic_pending'].append('parent_mode_direction_scope_not_verified')
    if context and context.get('branch')!=value['branch']:
        result['semantic_pending'].append('research_branch_differs_from_original_parent_profile')
    return result
