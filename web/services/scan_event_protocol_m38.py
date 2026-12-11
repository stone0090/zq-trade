"""M38 role-explicit proposals and raw structured fact claims; no model/network calls.

History is never recategorized. Only events the new model explicitly labels
branch enter a derived branch projection; all events enter the M37 fact layer.
"""
import json,copy,math
from typing import Literal
from pydantic import Field
from web.services.scan_event_extraction import Strict,Candidate as Candidate36,annotation
from web.services.scan_joint_m35.geometry import BRANCH_EVENTS,bind,validate
from web.services.scan_event_facts import diagnose,timestamp
from web.services.intent_research import digest
VERSION='chart-event-proposal-m38-v1'
NUMERIC_CLAIM_ATOL=0.01
class Claims(Strict):
    range_low:float|None
    range_high:float|None
    touches_selected_key_level:bool|None
    any_body_crosses_selected_key_level_in_direction:bool|None
    first_bar_opening_gap_amount:float|None
    any_opening_gap_exits_selected_key_level_in_direction:bool|None
class Event(Strict):
    role:Literal['branch','background']
    kind:Literal['structure','test','squeeze','startup','confirmation','prior_breakout','run','return','reaction','lean','concentration','observation','prior_release','adjustment']
    start_bar_id:str|None
    end_bar_id:str|None
    status:Literal['observed','candidate','unknown']
    visual_reason:str=Field(min_length=1,max_length=1200)
    rule_ref:str|None
    claimed_facts:Claims
class Candidate(Candidate36):
    events:list[Event]=Field(max_length=16)
class Proposal(Strict):
    version:Literal['chart-event-proposal-m38-v1']
    source_input_sha256:str=Field(pattern=r'^[0-9a-f]{64}$')
    image_sha256:str=Field(pattern=r'^[0-9a-f]{64}$')
    public_bundle_sha256:str=Field(pattern=r'^[0-9a-f]{64}$')
    chart_observation:str=Field(min_length=1,max_length=2000)
    candidates:list[Candidate]=Field(max_length=3)
    missing_evidence:list[str]=Field(max_length=25)

def load_original_json(text):
    def constant(value):raise ValueError('non-finite JSON:'+value)
    def unique(pairs):
        result={}
        for key,value in pairs:
            if key in result:raise ValueError('duplicate field:'+key)
            result[key]=value
        return result
    return json.loads(text,parse_constant=constant,object_pairs_hook=unique)

def parse(text,public,*,output_schema,rule_refs):
    raw=load_original_json(text)
    if output_schema!=Proposal.model_json_schema():raise ValueError('frozen schema unsupported')
    Proposal.model_validate(raw) # Validate original types; retain original JSON below.
    for k in ('source_input_sha256','image_sha256','public_bundle_sha256'):
        if raw[k]!=public[k]:raise ValueError('proposal binding mismatch:'+k)
    for candidate in raw['candidates']:
        for event in candidate['events']:
            if event['rule_ref'] is not None and event['rule_ref'] not in rule_refs:raise ValueError('unknown frozen generic rule reference:'+event['rule_ref'])
    return raw

def all_source_facts(public):
    """Every bar, no key level, preferred branch, event annotation or prior answer."""
    sweep={'source_input_sha256':public['source_input_sha256'],'image_sha256':public['image_sha256'],
           'candidates':[{'mode':None,'direction':None,'branch':None,'key_level':None,
                          'events':[{'kind':'observation','start_bar_id':public['bars'][0]['bar_id'],'end_bar_id':public['bars'][-1]['bar_id'],'status':'unknown'}]}]}
    result=diagnose(public,sweep);facts=result['candidates'][0]['events'][0]['facts']
    if facts is None:raise ValueError('cannot build uniform source arithmetic on invalid bar identities')
    columns=['bar_id','previous_close','opening_gap_amount','full_candle_range_gap_up','full_candle_range_gap_down','volume_ratio_to_prior_mean','volume_prior_count']
    rows=[[b[k] for k in columns] for b in facts['per_bar']]
    return {'version':'uniform-source-arithmetic-m38-v1','columns':columns,'rows':rows,
            'volume_window':20,'teacher_threshold':False,'selected_level':None,
            'scope':'every source bar, no selected model events or targeted correction',
            'limits':['prior supplied bar, not prior tick','volume descriptive, not time-normalized','no historical availability/calendar qualification']}

def evaluate(public,proposal):
    facts=diagnose(public,proposal);claims=[];branches=[]
    for ci,candidate in enumerate(proposal['candidates']):
        diagnostic=facts['candidates'][ci]
        for ei,event in enumerate(candidate['events']):
            actual=diagnostic['events'][ei];actual['role_as_proposed']=event['role']
            actual['role_in_original_protocol']='explicit M38 role, not retrospectively inferred'
            f=actual['facts'];direction=candidate['direction'];first=f['per_bar'][0] if f else None
            actual_values={
                'range_low':f['range_low'] if f else None,'range_high':f['range_high'] if f else None,
                'touches_selected_key_level':f['any_bar_touches_selected_level'] if f else None,
                'any_body_crosses_selected_key_level_in_direction':f['any_single_body_crosses_entire_level_up' if direction=='long' else 'any_single_body_crosses_entire_level_down'] if f else None,
                'first_bar_opening_gap_amount':first['opening_gap_amount'] if first else None,
                'any_opening_gap_exits_selected_key_level_in_direction':f['any_opening_gap_exits_level_up' if direction=='long' else 'any_opening_gap_exits_level_down'] if f else None}
            rows=[]
            for key,value in event['claimed_facts'].items():
                truth=actual_values[key]
                status='not_claimed' if value is None else 'unknown_actual' if truth is None else 'consistent' if (value is truth if isinstance(value,bool) else math.isclose(value,truth,rel_tol=0,abs_tol=NUMERIC_CLAIM_ATOL)) else 'inconsistent'
                rows.append({'field':key,'claim_as_supplied':value,'computed':truth,'state':status})
            claims.append({'candidate_index':ci,'event_index':ei,'role_as_proposed':event['role'],
                           'status_as_proposed':event['status'],'checks':rows,'as_of_usable':actual.get('as_of_usable'),
                           'narrative_as_supplied':event['visual_reason'],'narrative_semantic_review':'pending; arithmetic does not parse natural-language truth'})
        selected_indices=[i for i,e in enumerate(candidate['events']) if e['role']=='branch']
        projected=copy.deepcopy(candidate);projected['events']=[e for e in projected['events'] if e['role']=='branch']
        item={'candidate_index':ci,'mode_as_proposed':candidate['mode'],'direction_as_proposed':candidate['direction'],
              'branch_as_proposed':candidate['branch'],'original_branch_event_indices':selected_indices,
              'background_event_indices':[i for i,e in enumerate(candidate['events']) if e['role']=='background'],
              'geometry':None,'source_proposal_unchanged':True}
        try:
            supplied,pending=annotation(projected,public)
            bar_bound=timestamp(public['bar_cutoff'],public.get('timezone'))
            evaluation_bound=timestamp(public['evaluation_cutoff'],public.get('timezone'))
            effective_bound=min(bar_bound,evaluation_bound)
            temporal=[diagnostic['events'][i].get('as_of_usable') for i in selected_indices]
            item['selected_events_as_of_usable']=None if not temporal or any(t is None for t in temporal) else all(temporal)
            item['source_cutoff_authority']={'bar_cutoff':public['bar_cutoff'],'evaluation_cutoff':public['evaluation_cutoff'],'effective_geometry_cutoff':effective_bound.isoformat(),'source_rows_trimmed':False}
            geom=bind({'task_id':'M38-candidate-'+str(ci),'mode':supplied['mode'],'direction':supplied['direction'],
                       'branch':supplied['branch'],'instrument_type':public.get('instrument_type','unknown'),'origin':'M38_explicit_model_branch_projection_not_GT',
                       'level':supplied['level'],'events':supplied['events'],'rule_refs':supplied['rule_refs'],
                       'bars':public['bars'],'cutoff':effective_bound.isoformat()})
            item.update(annotation=supplied,pending_events=pending,geometry_input=geom,geometry=validate(geom))
            item['geometry_usable_for_supplied_cutoff']=item['selected_events_as_of_usable'] is True and item['geometry']['code_validation']=='met'
        except Exception as ex:item['projection_error']=type(ex).__name__+': '+str(ex)
        branches.append(item)
    return {'version':'event-collaboration-review-m38-v1','raw_proposal_sha256':digest(proposal),
            'facts_all_events':facts,'structured_claim_checks':claims,'explicit_branch_projections':branches,
            'numeric_claim_absolute_tolerance':NUMERIC_CLAIM_ATOL,'numeric_tolerance_authority':'rounding comparison only; no trading threshold',
            'narrative_semantics':'manual review pending; no automatic NLP verdict','semantic_decision':'UNKNOWN',
            'teacher_GT_credit':0,'quality_verified':False,'notification_eligible':False,'model_calls':0}

class RawBar(Strict):
    bar_id:str
    source_time:str
    open:float
    high:float
    low:float
    close:float
    volume:float
    bar_open:str|None=None
    bar_close:str|None=None
    available_at:str|None=None
class Arithmetic(Strict):
    version:Literal['uniform-source-arithmetic-m38-v1']
    columns:list[str]
    rows:list[list[str|float|bool|None]]
    volume_window:int
    teacher_threshold:Literal[False]
    selected_level:None
    scope:str
    limits:list[str]
class PublicInput(Strict):
    version:Literal['chart-event-input-m38-v1']
    symbol:str
    market:str
    instrument_type:str
    timeframe:str
    source_input_sha256:str=Field(pattern=r'^[0-9a-f]{64}$')
    image_sha256:str=Field(pattern=r'^[0-9a-f]{64}$')
    bar_cutoff:str
    evaluation_cutoff:str
    timezone:str
    bars:list[RawBar]=Field(min_length=1)
    distribution:dict|None
    evidence_limits:list[str]
    source_arithmetic:Arithmetic
    public_bundle_sha256:str=Field(pattern=r'^[0-9a-f]{64}$')
