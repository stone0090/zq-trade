"""Display-only condition evidence. Never qualifies a pool or a notification."""
import json
import copy

DIMENSIONS=('DL','PT','LK','SF','TY','DN')

def interval_refs(evidence,start_key,end_key,count_key,ids):
 a,b,count=(evidence.get(k) for k in (start_key,end_key,count_key))
 if any(type(v) is not int for v in (a,b,count)) or count<=0 or a<0 or a>b or b-a+1!=count:return []
 if a not in ids or b not in ids or count>len(ids) or any(i not in ids for i in range(a,b+1)):return []
 return sorted({a,b})

def observed_refs(dim,evidence,card,ids):
 if dim=='DL':
  refs=interval_refs(evidence,'structure_start_idx','structure_end_idx','kline_count',ids)
  return refs,'selected_structure' if refs else 'not_observed'
 cascade=card.get('early_terminated') is True or (card.get('lk_result') or {}).get('pending') is True or (card.get('sf_result') or {}).get('pending') is True
 if dim in ('TY','DN') and cascade:return [],'not_observed'
 if dim=='TY':
  refs=interval_refs(evidence,'squeeze_start_idx','squeeze_end_idx','squeeze_length',ids)
  return refs,'observed_squeeze' if refs else 'not_observed'
 if dim=='DN':
  trigger=evidence.get('trigger_idx');count=evidence.get('merged_count')
  if type(trigger) is int and trigger in ids and type(count) is int and 0<count<=len(ids) and all(i in ids for i in range(trigger-count+1,trigger+1)) and evidence.get('direction') in ('bullish','bearish'):
   return [trigger],'observed_trigger'
  if evidence.get('pending') is True:
   refs=interval_refs(card.get('ty_result') or {},'squeeze_start_idx','squeeze_end_idx','squeeze_length',ids)
   return refs,'squeeze_context_not_trigger' if refs else 'not_observed'
 return [],'not_observed'

def assessment(result,stage,result_id,task_id):
 card=result.get('score_card') or {};grades=result.get('grades') or {}
 from core.decision import resolve_analysis_direction
 direction=resolve_analysis_direction(result)
 from core.release_evidence import release_review
 review=release_review(card,grades.get('sf_grade'))
 blocked_release=review['required'] and (review['status']!='verified' or grades.get('sf_grade')=='3rd')
 joint=card.get('joint_judgement')
 if joint is not None:
  binding=joint.get('input_binding') or {}
  bound=binding.get('task_id')==task_id and binding.get('evaluation_stage')==stage
  evidence=copy.deepcopy((joint.get('original_answer') or {}).get('evidence',{})) if isinstance(joint.get('original_answer'),dict) else {}
  state=joint.get('decision','UNKNOWN') if bound else 'UNKNOWN'
  unknown=list(joint.get('unknown',[])) if bound else ['persistence_binding_mismatch']
  negative=list(joint.get('negative',[]))
  if direction=='unknown':
   unknown.append('direction');state='REJECT' if negative or state=='REJECT' else 'UNKNOWN'
  if blocked_release:
   rejected=review['status']=='rejected' or grades.get('sf_grade')=='3rd'
   evidence['SF']={**evidence.get('SF',{}),'status':'not_met' if rejected else 'unknown','reason':'；'.join(review['issues']) or ('当前仍为三级释放，需等待新独立结构；非永久否决' if grades.get('sf_grade')=='3rd' else '释放复核明确拒绝'),'evidence_ref':'score_card.release_phase_evidence','status_source':'release_evidence_guard'}
   (negative if rejected else unknown).append('release_phase')
   state='REJECT' if negative or state=='REJECT' else 'UNKNOWN'
  return {'schema_version':2,'evaluation_stage':stage,'result_id':result_id,'task_id':task_id,
          'state':state,
          'conditions':evidence,'waiting_items':joint.get('waiting',[]),
          'unknown_items':unknown,'release_review':review,
          'explicit_rejections':negative,'joint_judgement':joint,
          'input_binding':binding,'scan_task_context':joint.get('scan_task_context'),'adapter_checks':joint.get('adapter_checks'),
          'adapter_evidence':joint.get('adapter_evidence'),'facts':joint.get('facts',{}),'issues':joint.get('issues',[]),
          'original_rule_grades':card.get('rule_grades'),'original_model_grades':joint.get('original_grades'),
          'display_only':True,'notification_eligible':False,'teacher_GT_used':False,
          'verification_status':'M29_engineering_only_not_independent_quality_validation'}

 source=card.get('input_evidence') or {};conditions={}
 vision=result.get('engine')=='vision-rules-v1'
 model_reasons=(card.get('model_review') or {}).get('reasons') or {}
 bars=(source.get('dataset') or {}).get('bars') or [];ids={b.get('id') for b in bars if isinstance(b,dict)}
 for dim in DIMENSIONS:
  key=dim.lower();grade=grades.get(key+'_grade');evidence={} if vision else card.get(key+'_result') or {}
  reasons=evidence.get('reasoning') or []
  reason=model_reasons.get(key+'_grade') if vision else '；'.join(str(x) for x in reasons)
  if dim=='SF':
   if grade=='2nd':status='not_yet';reason=(reason+'；' if reason else '')+'二级释放：等待相应调整及证据复核'
   elif grade=='3rd':status='not_met';reason=reason or '三级释放：等待新的独立结构，不是永久否决'
   elif grade=='1st':status='met' if evidence.get('passed') is True else 'unknown'
   else:status='unknown'
  elif not vision and evidence.get('pending') is True:
   cascade=card.get('early_terminated') is True or (card.get('lk_result') or {}).get('pending') is True or (card.get('sf_result') or {}).get('pending') is True
   status='not_yet' if dim in ('TY','DN') and reasons and not cascade else 'unknown'
   reason=reason or dim+'尚无独立条件证据'
  elif grade=='C':status='not_met'
  elif grade=='B':status='unknown';reason=(reason+'；' if reason else '')+'B为瑕疵等级，具体条件待复核，不据此统一否决'
  elif grade in ('S','A') and evidence.get('passed') is True:status='met'
  else:status='unknown'
  refs,reference_role=observed_refs(dim,evidence,card,ids) if not vision else ([], 'unverified_model_no_index_binding')
  conditions[dim]={'grade':grade,'status':status,'reason':reason or dim+'缺少可核验的条件证据',
                    'bar_ids':refs,'bar_reference_role':reference_role,
                    'bar_reference_source':'score_card.ty_result' if reference_role=='squeeze_context_not_trigger' else 'score_card.'+key+'_result',
                    'evidence_ref':'score_card.'+key+'_result' if not vision else 'score_card.model_review',
                    'status_source':'legacy_algorithm_mapping' if not vision else 'unverified_model_mapping'}
 if grades.get('sf_grade')=='2nd':
  from core.release_evidence import release_review
  adjustment_review=review if not vision else {'status':'unverified','issues':['模型结果未提供可信调整核验']}
  adjustment={'status':'met' if adjustment_review['status']=='verified' else ('not_met' if adjustment_review['status']=='rejected' else 'unknown'),
              'reason':'相应调整证据已核验' if adjustment_review['status']=='verified' else '；'.join(adjustment_review.get('issues') or ['相应调整待复核']),
              'evidence_ref':'score_card.release_phase_evidence'}
  if adjustment['status']=='met':conditions['SF'].update(status='met',reason='二级释放的相应调整证据已核验；当前机会资格仍独立判断')
  elif adjustment['status']=='not_met':conditions['SF'].update(status='not_met',reason=adjustment['reason'])
 else:adjustment=None
 if blocked_release:
  release_status='not_met' if review['status']=='rejected' or grades.get('sf_grade')=='3rd' else 'not_yet' if grades.get('sf_grade')=='2nd' else 'unknown'
  conditions['SF'].update(status=release_status,
                          reason=('二级释放：等待相应调整及复核；' if grades.get('sf_grade')=='2nd' else '')+'；'.join(review['issues']) or ('当前仍为三级释放，需等待新独立结构；非永久否决' if grades.get('sf_grade')=='3rd' else '释放复核明确拒绝'),
                          evidence_ref='score_card.release_phase_evidence',status_source='release_evidence_guard')
 elif review['required'] and review['status']=='verified' and grades.get('sf_grade')=='1st':
  conditions['SF'].update(status='met',reason='本次冻结输入的释放阶段证据已复核；不代表交易许可',evidence_ref='score_card.release_phase_evidence',status_source='release_evidence_guard')
 waiting=[k for k,v in conditions.items() if v['status']=='not_yet']
 unknown=[k for k,v in conditions.items() if v['status']=='unknown']
 if direction=='unknown':unknown.append('direction')
 negative=[k for k,v in conditions.items() if v['status']=='not_met']
 if adjustment and adjustment['status']=='unknown':unknown.append('release_adjustment')
 return {'schema_version':1,'evaluation_stage':stage,'result_id':result_id,'task_id':task_id,
         'input_sha256':source.get('sha256'),'rule_version':(result.get('decision') or {}).get('strategy_version'),
         'rule_versions':{'decision':(result.get('decision') or {}).get('strategy_version'),'analysis':card.get('analysis_strategy_version'),'alert':((result.get('decision') or {}).get('alert') or {}).get('strategy_version')},
         'market':result.get('market'),'period':(source.get('dataset') or {}).get('period'),
         'market_data_provenance':card.get('market_data_provenance'),'engine':result.get('engine'),
         'mode':result.get('mode','standard'),'direction':direction,'decision_cutoff':result.get('last_data_time'),
         'conditions':conditions,'release_adjustment':adjustment,'release_review':review,'waiting_items':waiting,'unknown_items':unknown,'explicit_rejections':negative,
         'state':'REJECT' if negative else ('UNKNOWN' if unknown else ('WAIT' if waiting else 'CONDITIONS_MET')),
         'display_only':True,'notification_eligible':False,'teacher_GT_used':False,
         'verification_status':'engineering_mapping_not_M28_or_teacher_qualification'}

def save(conn,task,result_id,result,layer,now):
 stage='daily_pool' if layer=='daily' else 'entry_review'
 value=assessment(result,stage,result_id,task.get('id'))
 from web.services.two_layer_scan import research_task
 value['usage']='research' if research_task(conn,task) else 'normal_scan'
 conn.execute('INSERT OR REPLACE INTO scan_condition_states VALUES(?,?,?,?,?,?)',
              (task.get('id') or 'result:'+result_id,result_id,task['stock_id'],stage,json.dumps(value,ensure_ascii=False),now))
 return value

def save_failure(conn,task,layer,error,now):
 from web.services.two_layer_scan import research_task
 research=research_task(conn,task)
 prior=conn.execute('''SELECT r.id FROM scan_results r
 LEFT JOIN analysis_tasks t ON t.id=COALESCE(r.parent_task_id,r.task_id)
 LEFT JOIN scan_runs s ON s.id=t.scan_run_id
 WHERE r.stock_id=? AND (COALESCE(s.source,'')='research_manual')=?
 ORDER BY r.created_at DESC,r.rowid DESC LIMIT 1''',(task['stock_id'],int(research))).fetchone()
 stage='daily_pool' if layer=='daily' else 'entry_review'
 value={'schema_version':1,'evaluation_stage':stage,'result_id':None,'task_id':task['id'],'last_valid_result_id':prior[0] if prior else None,
        'state':'UNKNOWN','conditions':{k:{'grade':None,'status':'unknown','reason':'本次任务失败，没有新的条件证据','bar_ids':[]} for k in DIMENSIONS},
        'waiting_items':[],'unknown_items':list(DIMENSIONS),'explicit_rejections':[],'error':str(error)[:1000],
        'display_only':True,'notification_eligible':False,'teacher_GT_used':False}
 value['usage']='research' if research else 'normal_scan'
 conn.execute('INSERT OR REPLACE INTO scan_condition_states VALUES(?,?,?,?,?,?)',
              (task['id'],None,task['stock_id'],stage,json.dumps(value,ensure_ascii=False),now))
