"""Evidence-specific manual recognition; not an entry/position sizing policy."""
from core.intent.contracts import IntentDecision

POLICY_VERSION = 'intent-manual-qualification-v2'
LABELS = {
    'structure':'独立结构与积累', 'consumption':'积累与消耗',
    'key_tests':'至少三次有效测试', 'concentration':'价格重合与停留区域',
    'visual_quality':'视觉集中质量（经验）', 'profile_quality':'真实POC分布质量',
    'ty':'统一区间', 'startup':'启动力度与越位',
    'prior_breakout':'此前突破', 'noticeable_run':'明显运行', 'return':'返回关键区域',
    'reaction':'明显反应：夹角小、时间短、有力度',
    'limited_run':'运行极有限', 'lean':'正方向贴合集中区域（POC须价量证据）',
}
RULES = {
    'structure':'INT14-DL-ACCUMULATION', 'consumption':'INT14-SF-AVOID-CHASE',
    'key_tests':'INT-SLIDE-03', 'concentration':'INT-SLIDE-01',
    'visual_quality':'INT-PROFILE-02', 'profile_quality':'INT-PROFILE-01',
    'ty':'INT-BREAK-01','startup':'INT-BREAK-01',
    'prior_breakout':'INT-RETEST-01','noticeable_run':'INT-RETEST-01',
    'return':'INT-RETEST-01','reaction':'INT-RETEST-01',
    'limited_run':'INT-LEAN-01','lean':'INT-LEAN-01',
}
EVENT_KINDS = {
    'structure':{'structure'},'consumption':{'structure','run','breakout'},
    'key_tests':{'test'},'concentration':{'concentration'},
    'visual_quality':{'concentration'},'profile_quality':{'concentration'},
    'ty':{'ty'},'startup':{'startup'},'prior_breakout':{'breakout'},
    'noticeable_run':{'run'},'return':{'return'},'reaction':{'reaction'},
    'limited_run':{'run'},'lean':{'lean'},
}

def rule_for(case,name):
    if case['entry_form']=='poc_lean' and name=='prior_breakout':return 'INT-LEAN-01'
    return RULES[name]

def required(case):
    names=['structure','consumption']
    if case['location_branch']=='key_level': names += ['key_tests']
    else:
        names += ['concentration', 'visual_quality' if case['concentration_method']=='experienced_visual' and case['entry_form']!='poc_lean' else 'profile_quality']
    if case['entry_form']=='breakout': names += ['ty','startup']
    elif case['entry_form']=='poc_lean': names += ['prior_breakout','limited_run','lean','ty','startup']
    else:
        names += ['prior_breakout','noticeable_run','return']
        names += ['reaction'] if case['entry_form']=='retest_reaction' else ['ty','startup']
    return names

def evaluate(case,events,reviews,stale_issues):
    latest={}
    for r in reviews:
        if r['event_revision']==case['event_revision']:
            for c in r['criteria']: 
                if c['source_rule']==rule_for(case,c['criterion']):latest[c['criterion']]=c
    conditions=[]
    for name in required(case):
        r=latest.get(name)
        conditions.append({'criterion':name,'label':LABELS[name], 'state':r['state'] if r else 'unknown',
                           'reason':r['reason'] if r else '尚未审核当前事件版本','source_rule':rule_for(case,name)})
    failed=[c['label'] for c in conditions if c['state']=='fail']
    missing=[c['label'] for c in conditions if c['state'] in ('unknown','not_yet')]
    state='fail' if failed else 'unknown' if missing or stale_issues else 'pass'
    result = {'strategy_mode':'intent','policy_version':POLICY_VERSION,'recognition':state,
            'conditions':conditions,'failed':failed,'missing':missing,'stale_issues':stale_issues,
            'research_watch_eligible':state=='pass' and not stale_issues,
            'entry_qualification':'unknown','entry_missing':['意图路径有效止损规则','风险/仓位资格尚未核验'],
            'trade_alert_eligible':False,'position_size':None,'teacher_gt':False}

    timing = next((r['timing'] for r in reversed(reviews) if r['event_revision']==case['event_revision'] and r.get('timing')), {})
    if timing.get('state') == 'fail':
        result.update(recognition='fail',research_watch_eligible=False)
        result['failed'].append('触发前证据与时间复核否定')
    missing_evidence = list(result['missing'])
    if timing.get('state') != 'pass':missing_evidence.append('证据可见时刻与研究判断时刻待复核')
    technical = 'REJECT' if result['recognition']=='fail' else ('ELIGIBLE' if result['recognition']=='pass' and timing.get('state')=='pass' else 'REVIEW')
    if technical == 'REVIEW' and not stale_issues and timing.get('state')=='pass' and any(c['state']=='not_yet' for c in conditions) and not any(c['state']=='unknown' for c in conditions):technical='WAIT'
    result['research_watch_eligible'] = technical == 'ELIGIBLE' and not stale_issues
    bars=case.get('input',{}).get('dataset',{}).get('bars',[])
    result.update(entry_subtype=case['entry_form'],technical_status=technical,timing_review=timing,
        missing_evidence=missing_evidence,observable_facts={'bar_count':len(bars),'event_ranges':[{'kind':e['kind'],'start_bar':e['start_bar'],'end_bar':e['end_bar'],'bar_count':e['end_bar']-e['start_bar']+1} for e in events], 'qualitative_quality_automatically_inferred':False},
        risk_plan_interface={'source_kind':'intent','source_record_id':case.get('id'),'input_sha256':case.get('input_sha256'),'cutoff':case.get('cutoff'),'technical_status':technical,'plan_ready':False,'requires':['有效止损','正常风险预算与币种','数量单位/乘数/费用','基本面与财报复核'],'trade_alert_eligible':False})
    return IntentDecision.model_validate(result).model_dump()


def branch_contracts():
    """Four-form evidence slots, not inferred quality or automatic pattern detection."""
    result=[]
    for form in ('breakout','retest_ty','retest_reaction','poc_lean'):
        branches=('concentration',) if form=='poc_lean' else (('key_level',) if form.startswith('retest') else ('key_level','concentration'))
        for branch in branches:
            case={'entry_form':form,'location_branch':branch,'concentration_method':'price_visual'}
            result.append({'entry_subtype':form,'location_branch':branch,'conditions':[{'criterion':n,'state':'unknown','source_rule':rule_for(case,n),'event_kinds':sorted(EVENT_KINDS[n])} for n in required(case)],'technical_status':'REVIEW','requires_manual_qualitative_evidence':True,'requires_real_price_volume':branch=='concentration','trade_alert_eligible':False})
    return {'policy_version':POLICY_VERSION,'source_authority':'provisional_course_text_manual_research','original_audio_verified':False,'branches':result,'timing_required':True,'automatic_pattern_recognition':False}
