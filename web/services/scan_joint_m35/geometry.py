"""Stdlib-only event/geometry prototype. No pattern recognition or policy approval."""
import copy,hashlib,json,math
from datetime import datetime

BRANCH_EVENTS={
 ('standard','ordinary'):('structure','tests','squeeze','confirmation'),
 ('standard','general_DL_experience'):('structure','tests','squeeze','confirmation'),
 ('standard','stock_long_low_POC'):('structure','tests','squeeze','confirmation'),
 ('intent','key_level_breakout'):('structure','tests','squeeze','startup'),
 ('intent','key_level_pullback_breakout'):('structure','tests','prior_breakout','run','return','squeeze','startup'),
 ('intent','key_level_pullback_reaction'):('structure','tests','prior_breakout','run','return','reaction'),
 ('intent','poc_reliance_breakout'):('structure','prior_breakout','run','lean','squeeze','startup'),
 ('intent','poc_direct_breakout'):('structure','concentration','squeeze','startup'),
}
def sha(obj):return hashlib.sha256(json.dumps(obj,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
def bind(body):return {**copy.deepcopy(body),'input_sha256':sha(body)}

def mirror(inp):
 """Create a separate synthetic reflected fixture; never mutate original input."""
 result=copy.deepcopy(inp);result.pop('input_sha256',None)
 center=max(b['high'] for b in result['bars'])+min(b['low'] for b in result['bars'])
 for b in result['bars']:
  b.update(open=center-b['open'],close=center-b['close'],high=center-b['low'],low=center-b['high'])
 if 'level' in result:result['level']=[center-result['level'][1],center-result['level'][0]]
 result['direction']='short' if result['direction']=='long' else 'long'
 result['task_id']=result['task_id']+':synthetic-mirror'
 result['origin']='synthetic_price_reflection_not_market_observation'
 # A volume profile is not mirrored into an actual supplier-qualified profile.
 result.pop('distribution',None)
 return bind(result)


def validate(inp):
 out={'version':'m35-shadow-event-chain-v1','input_sha256':inp.get('input_sha256') if isinstance(inp,dict) else None,
      'code_validation':'unknown','facts':{},'issues':[],'semantic_pending':[],
      'key_location_qualification':'unknown','semantic_decision':'UNKNOWN',
      'rule_source_authority':'caller_reference_not_independent_source_review',
      'policy':'unknown','model_evidence_review':'unknown','quality_verified':False,
      'notification_eligible':False,'production_support_claim':False,
      'failure_scope':'supplied_event_annotation_consistency_only_not_teacher_trade_or_instrument_veto',
      'selected_level_authority':'caller_annotation_not_an_independently_verified_teacher_threshold'}
 def issue(code,owner='engineering'):out['issues'].append({'code':code,'owner':owner})
 if not isinstance(inp,dict):issue('invalid_envelope','format');return out
 try:
  if inp.get('input_sha256')!=sha({k:v for k,v in inp.items() if k!='input_sha256'}):raise ValueError('input_sha_mismatch')
  mode,branch,direction=(inp[k] for k in ('mode','branch','direction'))
  if direction not in ('long','short') or (mode,branch) not in BRANCH_EVENTS:raise ValueError('unsupported_scope')
  if branch=='stock_long_low_POC' and (direction!='long' or inp.get('instrument_type')!='stock'):raise ValueError('stock_long_exception_not_symmetric')
  if mode=='intent' and any(k in inp for k in ('grades','standard_grades')):raise ValueError('intent_standard_grades_forbidden')
  bars=inp['bars'];events=inp['events'];cutoff=datetime.fromisoformat(inp['cutoff'])
  if not bars or not isinstance(events,dict):raise ValueError('missing_bars_or_events')
  for i,b in enumerate(bars):
   if b['bar_id']!=f'b{i}':raise ValueError('bar_numbering_mismatch')
   nums=[b[k] for k in ('open','high','low','close','volume')]
   if any(type(v) not in (int,float) or not math.isfinite(v) for v in nums):raise ValueError('invalid_numeric_bar')
   if not b['low']<=b['open']<=b['high'] or not b['low']<=b['close']<=b['high'] or b['volume']<0:raise ValueError('invalid_ohlcv')
   time=datetime.fromisoformat(b['source_time'])
   if (time.tzinfo is None)!=(cutoff.tzinfo is None):raise ValueError('mixed_time_offset')
   if time>cutoff:raise ValueError('future_bar')
   if i and time<=datetime.fromisoformat(bars[i-1]['source_time']):raise ValueError('unsorted_time')
  if inp.get('level') is None:
   out['semantic_pending'].append('missing_key_level');return out
  level=inp['level']
  if not isinstance(level,list) or len(level)!=2 or any(type(v) not in (int,float) or not math.isfinite(v) for v in level) or level[0]>level[1]:raise ValueError('invalid_level')
  def span(value):
   if not isinstance(value,list) or len(value)!=2 or any(type(v)!=int for v in value):raise ValueError('invalid_event_indices')
   a,b=value
   if not 0<=a<=b<len(bars):raise ValueError('missing_or_future_event_reference')
   return a,b
  ranges={}
  allowed=set(BRANCH_EVENTS[mode,branch])|{'observation'}
  if mode=='standard':allowed|={'prior_release','adjustment'}
  if set(events)-allowed:raise ValueError('unrelated_branch_event')
  for key,value in events.items():ranges[key]=[span(x) for x in value] if key=='tests' else span(value)
  out['facts']['event_ranges']={k:[list(z) for z in v] if k=='tests' else list(v) for k,v in ranges.items()}
  if 'structure' in ranges:out['facts']['structure_count']=ranges['structure'][1]-ranges['structure'][0]+1
  missing=[k for k in BRANCH_EVENTS[mode,branch] if k not in ranges]
  if missing:out['semantic_pending']+=['missing_event:'+k for k in missing];return out
  low,high=level;sign=1 if direction=='long' else -1
  def touch(pair):return any(b['low']<=high and b['high']>=low for b in bars[pair[0]:pair[1]+1])
  def before(a,b):
   if ranges[a][1]>ranges[b][0]:raise ValueError('chain_order:'+a+'->'+b)
   if ranges[a][1]==ranges[b][0]:out['semantic_pending'].append('same_bar_order:'+a+'->'+b)
  structure=ranges['structure'];out['facts']['structure_count']=structure[1]-structure[0]+1
  if mode=='standard':
   phase=inp.get('release_phase')
   if phase not in (None,'1st','2nd','3rd'):raise ValueError('invalid_release_phase')
   out['facts']['declared_release_phase']=phase
   if branch=='ordinary' and out['facts']['structure_count']<90:out['semantic_pending'].append('ordinary_structure_below90_requires_separate_branch')
   if phase=='2nd':out['semantic_pending'].append('SF2_adjustment_semantic_review')
   if phase=='3rd':
    prior=ranges.get('prior_release')
    out['facts']['new_structure_after_release']=bool(prior and structure[0]>prior[1])
    out['semantic_pending'].append('SF3_new_structure_and_current_phase_review')
  if 'tests' in ranges:
   tests=sorted(ranges['tests']);out['facts']['test_count']=len(tests)
   if len(tests)<3:out['semantic_pending'].append('key_level_test_count_below_three')
   for i,pair in enumerate(tests):
    if pair[0]==pair[1] or not touch(pair):raise ValueError('test_missing_touch_or_reaction_interval')
    if i:
     prior=tests[i-1];gap=bars[prior[1]+1:pair[0]]
     if prior[1]>=pair[0] or not any(b['low']>high or b['high']<low for b in gap):raise ValueError('tests_not_independent')
   out['facts']['tests_before_structure']=any(t[0]<structure[0] for t in tests)
   if out['facts']['tests_before_structure']:out['semantic_pending'].append('cross_structure_test_authority')
  if 'tests' in ranges:
   target='prior_breakout' if 'prior_breakout' in ranges else 'squeeze'
   if target in ranges and any(pair[1]>=ranges[target][0] for pair in ranges['tests']):raise ValueError('tests_not_before_selected_trigger_chain')
  if 'prior_breakout' in ranges:
   before('prior_breakout','run')
   before('run','lean' if 'lean' in ranges else 'return')
  for name in ('return','lean'):
   if name in ranges:
    out['facts'][name+'_touches_level']=touch(ranges[name])
    if not touch(ranges[name]):raise ValueError(name+'_does_not_touch_level')
  if 'reaction' in ranges:
   before('return','reaction');a,b=ranges['reaction']
   out['facts']['reaction_bar_count']=b-a+1
   out['facts']['reaction_directional_change']=sign*(bars[b]['close']-bars[a]['open'])
   out['facts']['reaction_elapsed_seconds']=(datetime.fromisoformat(bars[b]['source_time'])-datetime.fromisoformat(bars[a]['source_time'])).total_seconds()
   out['semantic_pending']+=['small_angle_threshold','short_time_threshold','forceful_reaction_semantics']
  if 'squeeze' in ranges:
   a,b=ranges['squeeze'];out['facts']['squeeze_count']=b-a+1
   if not structure[0]<=a<=b<=structure[1]:raise ValueError('squeeze_outside_structure')
   if 'return' in ranges:before('return','squeeze')
   if 'lean' in ranges:before('lean','squeeze')
  for name in ('prior_breakout','startup','confirmation'):
   if name in ranges:
    a,b=ranges[name];last=bars[b]['close']
    out['facts'][name+'_directional_close_margin']=last-high if direction=='long' else low-last
    if out['facts'][name+'_directional_close_margin']<=0:raise ValueError('wick_only_or_wrong_direction:'+name)
    if name!='prior_breakout' and 'squeeze' in ranges:before('squeeze',name)
    out['facts'][name+'_ohlc']={'open':bars[a]['open'],'high':max(z['high'] for z in bars[a:b+1]),'low':min(z['low'] for z in bars[a:b+1]),'close':last}
  if 'confirmation' in ranges:
   a,b=ranges['confirmation'];out['facts']['confirmation_count']=b-a+1
   if 'squeeze' in ranges:
    out['facts']['gap_count']=a-ranges['squeeze'][1]-1
    if out['facts']['gap_count']>1:out['semantic_pending'].append('standard_gap_exception_review')
   if 'observation' in ranges:
    x,y=ranges['observation'];out['facts']['observation_count']=y-x+1
    if not x<=a<=b<=y:raise ValueError('confirmation_outside_observation')
   if b-a+1>3:out['semantic_pending'].append('standard_confirmation_over_three_policy')
  if branch.startswith('poc_') or branch in ('general_DL_experience','stock_long_low_POC'):
   out['semantic_pending']+=['real_distribution_source','frozen_profile_range','POC_concentration_quality']
   out['facts']['distribution_supplied']=isinstance(inp.get('distribution'),dict)
  if branch=='general_DL_experience':out['semantic_pending']+=['concentration_and_prominent_POC_both_required','independent_exception_review']
  if branch=='stock_long_low_POC':out['semantic_pending']+=['price_30pct_anchor_authority','low_volume_dominance','stock_long_only_source_review']
  if branch.startswith('key_level_pullback'):out['semantic_pending'].append('prior_run_meaningful_quality')
  if branch=='poc_reliance_breakout':out['semantic_pending'].append('prior_run_extremely_limited_quality')
  refs=inp.get('rule_refs') or {}
  missing_rules=[k for k in BRANCH_EVENTS[mode,branch] if not isinstance(refs.get(k),str) or not refs[k].strip()]
  out['semantic_pending']+=['missing_rule_source:'+k for k in missing_rules]
  out['code_validation']='unknown' if missing_rules else 'met'
  out['semantic_pending'].append('common_key_location_PT_semantic_review')
  out['semantic_pending']+=['independent_structure_quality','accumulation_vs_consumption','teacher_rule_source_review','model_or_manual_visual_quality','risk_plan']
 except (ValueError,TypeError,KeyError,IndexError) as ex:
  issue(str(ex) if isinstance(ex,ValueError) else type(ex).__name__)
  out['code_validation']='not_met'
 return out
