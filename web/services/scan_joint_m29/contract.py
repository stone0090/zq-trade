"""Frozen research adapter. No network, model calls, teacher labels or notification."""
import json,hashlib,math
from pathlib import Path
from .schema import errors as schema_errors
from datetime import datetime
VERSION='joint-evidence-m32-time-v1'
DIMS=('DL','PT','LK','SF','TY','DN')
STATES=('met','not_met','not_yet','unknown')
BRANCHES=('ordinary','general_DL_experience','stock_long_low_POC')
INTENT={
 'key_level_breakout':('independent_trade_structure','at_least_three_tests_with_reaction','squeeze_plus_start_candle'),
 'key_level_pullback_breakout':('independent_trade_structure','prior_breakout','prior_meaningful_run','return_to_level','squeeze_plus_start_candle'),
 'key_level_pullback_reaction':('independent_trade_structure','prior_breakout','prior_meaningful_run','return_to_level','small_angle_short_time_forceful_reaction'),
 'poc_reliance_breakout':('independent_trade_structure','prior_poc_breakout','extremely_limited_run','price_reattaches_poc','squeeze_plus_start_candle'),
 'poc_direct_breakout':('independent_trade_structure','price_overlap_concentration_zone','volume_profile_verifies_poc','squeeze_plus_start_candle_breaks_poc')}
def sha(value):return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
def ident(v):return isinstance(v,str) and bool(v.strip())
class InputError(ValueError):pass

def time_after(left,right):
    try:a,b=datetime.fromisoformat(left),datetime.fromisoformat(right)
    except ValueError:return left>right
    if (a.tzinfo is None)!=(b.tzinfo is None):raise InputError('mixed_time_offset')
    return a>b

def validate_bars(bars,cutoff):
    if not isinstance(bars,list) or not bars:raise InputError('missing_bars')
    for i,b in enumerate(bars):
        if not isinstance(b,dict) or b.get('bar_id')!=f'b{i}':raise InputError('bar_numbering_mismatch')
        nums=[b.get(k) for k in ('open','high','low','close','volume')]
        if any(isinstance(z,bool) or not isinstance(z,(int,float)) or not math.isfinite(z) for z in nums):raise InputError('invalid_ohlcv_type')
        if not b['low']<=b['open']<=b['high'] or not b['low']<=b['close']<=b['high'] or b['volume']<0:raise InputError('invalid_ohlcv')
        if not ident(b.get('source_time')):raise InputError('missing_source_time')
        if i and not time_after(b['source_time'],bars[i-1]['source_time']):raise InputError('unsorted_source_time')
        if time_after(b['source_time'],cutoff):raise InputError('future_source_row')
        for name in ('bar_open','bar_close','available_at'):
            if b.get(name) is not None:
                if not ident(b[name]):raise InputError('invalid_bar_time:'+name)
                try:
                    time=datetime.fromisoformat(b[name]);bound=datetime.fromisoformat(cutoff)
                    if time.tzinfo is None or bound.tzinfo is None:raise InputError('unqualified_time_offset:'+name)
                    if time>bound:raise InputError('future_bar_time:'+name)
                except ValueError as ex:raise InputError('invalid_time:'+name) from ex

def freeze_input(*,request_id,task_id,source,source_sha256,bars,image_sha256,cutoff,timezone,mode,direction,stage,branch,rule_version):
    if any(not ident(v) for v in (request_id,task_id,source,source_sha256,image_sha256,cutoff,timezone,rule_version)):raise InputError('missing_input_identity')
    if mode not in ('standard','intent') or direction not in ('long','short') or stage not in ('daily_pool','entry_review'):raise InputError('invalid_context')
    validate_bars(bars,cutoff)
    # source_time ordering is a lexical recorded-source boundary, NOT exchange
    # timezone, provider availability or completed-bar proof.
    body=dict(version=VERSION,request_id=request_id,task_id=task_id,source=source,source_sha256=source_sha256,bars=bars,image_sha256=image_sha256,decision_cutoff=cutoff,timezone=timezone,mode=mode,direction=direction,evaluation_stage=stage,branch=branch,rule_version=rule_version,time_qualification='unknown',distribution=None)
    return {**body,'input_sha256':sha(body)}

def evaluate(inp,answer,*,adapter_checks=None,review_registry=None):
    out=dict(version=VERSION,decision='UNKNOWN',issues=[],facts={},original_answer=answer,original_grades=None,notification_eligible=False,teacher_GT_credit=0,production_quality_verified=False)
    def issue(code,owner):out['issues'].append(dict(code=code,owner=owner))
    if not isinstance(inp,dict) or not isinstance(answer,dict):issue('invalid_envelope','format');return out
    for obj,file,owner in [(inp,'public_input.schema.json','input'),(answer,'model_output.schema.json','format')]:
        problems=schema_errors(obj,json.loads((Path(__file__).parent/file).read_text()))
        if problems:issue('schema:'+','.join(problems[:3]),owner);return out
    body={k:v for k,v in inp.items() if k!='input_sha256'}
    try:actual_sha=sha(body)
    except (ValueError,TypeError):issue('non_json_input','input');return out
    if actual_sha!=inp.get('input_sha256'):issue('input_hash_mismatch','input');return out
    keys=('request_id','task_id','input_sha256','image_sha256','decision_cutoff','timezone','mode','direction','evaluation_stage','branch','rule_version')
    if any(not ident(inp.get(k)) or answer.get(k)!=inp.get(k) for k in keys):issue('binding_mismatch','provenance');return out
    allowed=set(keys)|{'evidence','segments','grades','current_phase','key_level'}
    if set(answer)-allowed or not {'evidence','segments'}<=set(answer):issue('model_extra_or_missing_fields','format');return out
    if inp.get('mode')=='standard' and (not isinstance(answer.get('grades'),dict) or set(answer['grades'])!=set(DIMS) or any(v is not None and not isinstance(v,str) for v in answer['grades'].values())):issue('invalid_original_grades','format');return out
    bars=inp.get('bars')
    try:validate_bars(bars,inp['decision_cutoff'])
    except InputError as ex:issue(str(ex),'input');return out
    ids=[b.get('bar_id') for b in bars] if isinstance(bars,list) and all(isinstance(b,dict) for b in bars) else []
    if not ids or any(not ident(k) for k in ids) or len(ids)!=len(set(ids)):issue('invalid_bar_ids','input');return out
    index={v:i for i,v in enumerate(ids)};checks=adapter_checks if isinstance(adapter_checks,dict) else {};registry=review_registry if isinstance(review_registry,dict) else {}
    evidence=answer.get('evidence');mode=inp['mode'];branch=inp['branch'];stage=inp['evaluation_stage']
    required=DIMS if mode=='standard' else INTENT.get(branch)
    if required is None or (mode=='standard' and branch not in BRANCHES):issue('unknown_branch','policy');return out
    if not isinstance(evidence,dict) or set(evidence)!=set(required):issue('missing_named_evidence','format');return out
    if mode=='intent' and ('grades' in answer or 'conditions' in answer):issue('intent_standard_grades_forbidden','mode');return out
    out['original_grades']=answer.get('grades')
    for name,v in evidence.items():
        if not isinstance(v,dict) or v.get('status') not in STATES or not ident(v.get('reason')) or not isinstance(v.get('bar_ids'),list):issue('invalid_evidence:'+name,'format');return out
        refs=v['bar_ids']
        if any(not ident(k) for k in refs):issue('invalid_reference_type:'+name,'format');return out
        if any(k not in index for k in refs):issue('future_or_missing_reference:'+name,'evidence');return out
        if v['status']!='unknown' and not refs:issue('missing_reference:'+name,'evidence');return out
    segments=answer.get('segments')
    if not isinstance(segments,dict):issue('invalid_segments','format');return out
    def span(name,optional=False):
        value=segments.get(name)
        if value is None and optional:return None
        if not isinstance(value,list) or len(value)!=2 or any(not ident(k) or k not in index for k in value):raise InputError('invalid_span:'+name)
        a,b=[index[k] for k in value]
        if a>b:raise InputError('reversed_span:'+name)
        return a,b
    try:
        structure=span('structure');ty=span('squeeze',True);observation=span('momentum_observation',True)
        if ty and not structure[0]<=ty[0]<=ty[1]<=structure[1]:raise InputError('squeeze_not_in_structure')
        confirmation=segments.get('momentum_confirmation',[])
        if not isinstance(confirmation,list) or any(not ident(k) or k not in index for k in confirmation):raise InputError('invalid_confirmation')
        ci=[index[k] for k in confirmation]
        if ci and (ci!=list(range(ci[0],ci[-1]+1)) or not observation or not observation[0]<=ci[0]<=ci[-1]<=observation[1]):raise InputError('confirmation_not_contiguous_in_observation')
        if ci and ty and ci[0]<=ty[1]:raise InputError('confirmation_before_squeeze_end')
        segment=bars[structure[0]:structure[1]+1]
        out['facts'].update(structure_count=len(segment),squeeze_count=ty[1]-ty[0]+1 if ty else None,observation_count=observation[1]-observation[0]+1 if observation else None,confirmation_count=len(ci),gap_count=ci[0]-ty[1]-1 if ci and ty else None,structure_close_change=segment[-1]['close']-segment[0]['close'])
        if ci:
            run=[bars[i] for i in ci];out['facts']['confirmation_ohlc']=dict(open=run[0]['open'],high=max(z['high'] for z in run),low=min(z['low'] for z in run),close=run[-1]['close'])
        level=answer.get('key_level')
        if isinstance(level,(int,float)) and not isinstance(level,bool) and math.isfinite(level):out['facts']['body_crossing_bar_ids']=[z['bar_id'] for z in segment if min(z['open'],z['close'])<level<max(z['open'],z['close'])]
    except InputError as ex:issue(str(ex),'evidence');return out
    active=required if stage=='entry_review' or mode=='intent' else ('DL','PT','LK','SF')
    negative=[];pending=[];unknown=[]
    for name in active:
        s=evidence[name]['status']
        (negative if s=='not_met' else pending if s=='not_yet' else unknown if s=='unknown' else []).append(name)
    # No model/fixture self-attestation. Caller owns checks; registry must be
    # independent reviewed source evidence, never model payload or fixture flags.
    gates=['source','cutoff','closed_bars','policy','model_evidence_review']
    gates+=['candidate_policy'] if stage=='daily_pool' else ['risk','fundamentals']
    for k in gates:
        if checks.get(k)=='not_met':negative.append(k);issue(k,'adapter')
        elif checks.get(k)!='met':unknown.append(k);issue('unknown:'+k,'adapter')
    def reviewed_exception(name):
        v=registry.get(name)
        return isinstance(v,dict) and v.get('authority')=='independent_source_review' and v.get('fixture') is False and ident(v.get('source_sha256')) and v.get('audio_verified') is True
    if mode=='standard':
        if branch=='ordinary' and len(segment)<90:unknown.append('DL_boundary');issue('ordinary_DL_short_requires_named_branch','policy')
        if branch!='ordinary':
            valid_review=registry.get(branch)
            authentic=isinstance(valid_review,dict) and valid_review.get('authority')=='independent_source_review' and valid_review.get('fixture') is False and ident(valid_review.get('source_sha256')) and valid_review.get('audio_verified') is True
            distribution=inp.get('distribution');source_ok=isinstance(distribution,dict) and ident(distribution.get('source_sha256')) and checks.get('distribution')=='met'
            if not authentic or not source_ok:unknown.append('exception_source');issue('unverified_exception_or_distribution','policy')
            if branch=='general_DL_experience' and not (checks.get('concentration_region')=='met' and checks.get('prominent_POC')=='met'):unknown.append('general_DL_dual_condition')
            if branch=='stock_long_low_POC' and not (inp.get('instrument_type')=='stock' and inp['direction']=='long' and checks.get('low_POC')=='met' and checks.get('low_volume_dominant')=='met'):unknown.append('stock_long_specific_context')
        phase=(answer.get('grades') or {}).get('SF') if isinstance(answer.get('grades'),dict) else None
        if phase=='2nd' and checks.get('release_adjustment')!='met':pending.append('SF_adjustment');issue('SF2_wait_adjustment','phase')
        if phase=='3rd':
            previous=segments.get('prior_release_end');resolved=answer.get('current_phase')
            if not ident(previous) or previous not in index or structure[0]<=index.get(previous,-1) or checks.get('new_structure')!='met' or resolved not in ('1st','2nd'):pending.append('SF_new_structure');issue('SF3_wait_new_structure','phase')
            elif resolved=='2nd' and checks.get('release_adjustment')!='met':pending.append('SF_adjustment')
        if stage=='entry_review':
            if evidence['TY']['status']=='met' and not ty:unknown.append('missing_TY_span')
            if ty and out['facts']['squeeze_count']<4 and (checks.get('TY_exception')!='met' or not reviewed_exception('TY_exception')):unknown.append('TY_exception')
            if evidence['DN']['status']=='met' and not ci:unknown.append('missing_DN_confirmation')
            if len(ci)>3:unknown.append('DN_confirmation_policy');issue('confirmation_over_three_requires_rule_review','policy')
            if out['facts']['gap_count'] is not None and out['facts']['gap_count']>1 and (checks.get('gap_exception')!='met' or not reviewed_exception('gap_exception')):unknown.append('gap_exception')
    elif branch.startswith('poc_'):
        distribution=inp.get('distribution')
        if not isinstance(distribution,dict) or not ident(distribution.get('source_sha256')) or checks.get('distribution')!='met':unknown.append('distribution')
    out.update(waiting=sorted(set(pending)),unknown=sorted(set(unknown)),negative=sorted(set(negative)))
    out['decision']='REJECT' if negative else 'UNKNOWN' if unknown else 'WAIT' if pending else 'WATCH_CANDIDATE' if stage=='daily_pool' else 'ALLOW_CANDIDATE'
    return out
