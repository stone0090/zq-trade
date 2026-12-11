"""Freeze scan inputs and retain M29 research decisions; no outbound actions."""
import hashlib
import json
import uuid
from datetime import datetime
from zoneinfo import ZoneInfo
from pathlib import Path
from .scan_joint_m29.contract import freeze_input, evaluate, sha

BINDINGS = ('request_id', 'task_id', 'input_sha256', 'image_sha256',
            'decision_cutoff', 'timezone', 'mode', 'direction',
            'evaluation_stage', 'branch', 'rule_version')


def freeze_scan(result, png, chart_dir, *, task_id, stage, branch):
    if result.get('mode') not in ('standard', 'intent') or result.get('direction') not in ('long', 'short'):
        raise ValueError('扫描缺少显式策略模式或方向，不能猜测绑定')
    evidence = result['score_card']['input_evidence']
    data = evidence['dataset']
    if sha(data) != evidence.get('sha256'):
        raise ValueError('行情输入 SHA 不一致')
    context = result['score_card'].get('scan_task_context')
    if context:
        if context.get('context_sha256') != sha({k:v for k,v in context.items() if k != 'context_sha256'}):
            raise ValueError('扫描任务范围 SHA 不一致')
        if any(context.get(k) != v for k,v in {'task_id':task_id,'evaluation_stage':stage,
                'branch':branch,'mode':result['mode'],'direction':result['direction']}.items()):
            raise ValueError('扫描任务范围与冻结输入不一致')
    zone = data.get('timezone')
    qualified = zone in ('Asia/Shanghai','Asia/Hong_Kong','America/New_York') and data.get('bar_time_convention') == 'completed_bar_end_exchange_local'
    def timestamp(value):
        time = datetime.fromisoformat(value)
        return (time.replace(tzinfo=ZoneInfo(zone)) if time.tzinfo is None else time.astimezone(ZoneInfo(zone))).isoformat()
    cutoff = timestamp(result['last_data_time']) if qualified else result['last_data_time']
    receipt=(result['score_card'].get('market_data_provenance') or {}).get('source_receipt')
    if isinstance(receipt,dict) and receipt.get('version')=='research-quotes-m32-v1':
        cutoff=receipt['evaluation_cutoff']
    bars = []
    for i, row in enumerate(data['bars']):
        bar = {'bar_id': f'b{i}', 'source_time': timestamp(row['time']) if qualified else row['time'],
               **{k.lower(): row[k] for k in ('Open', 'High', 'Low', 'Close', 'Volume')}}
        for key in ('bar_open', 'bar_close', 'available_at'):
            if key in row:
                bar[key] = row[key]
        bars.append(bar)
    request_id = uuid.uuid4().hex
    public = freeze_input(request_id=request_id, task_id=task_id,
        source='scan-dataset:' + data.get('symbol', 'unknown') + (':context:' + context['context_sha256'] if context else '') + (':receipt:' + sha(receipt) if isinstance(receipt,dict) else ''),
        source_sha256=evidence['sha256'], bars=bars,
        image_sha256=hashlib.sha256(png).hexdigest(),
        cutoff=cutoff, timezone=data.get('timezone') or 'unknown',
        mode=result['mode'], direction=result['direction'],
        stage=stage, branch=branch,
        rule_version=(context or {}).get('rule_version') or (result.get('decision') or {}).get('strategy_version') or 'unversioned')
    public['time_qualification'] = 'exchange_local_offset_binding' if qualified else 'unknown'
    if 'bar_time_convention' in data:public['bar_time_convention']=data['bar_time_convention']
    public['market']=result['market']
    public['input_sha256']=sha({k:v for k,v in public.items() if k!='input_sha256'})
    directory = Path(chart_dir) / 'scan_evidence' / request_id
    directory.mkdir(parents=True, exist_ok=False)
    (directory / 'input.png').write_bytes(png)
    write_json(directory / 'input.json', public)
    write_json(directory / 'source_dataset.json', data)
    write_json(directory / 'provenance.json', {
        'market_data_provenance': result['score_card'].get('market_data_provenance'),
        'source_dataset_sha256': evidence['sha256'],
        'rule_grades': result.get('grades'), 'teacher_GT_used': False,
        'scan_task_context':context,
        'qualification': 'hash consistency only; independent source/time review pending'})
    return public, directory


def write_json(path, value):
    # Exclusive creation keeps each request's original evidence immutable.
    with Path(path).open('x', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2, allow_nan=False)


def fuse_scan(result, public, answer, directory, *, error=None):
    from .analysis_contract import AnalysisResult
    checks, proof = adapter_evidence(result, public)
    from .qualification_reader import resolve_public
    qualification = resolve_public(public)
    checks.update(qualification['checks'])
    proof['qualification_ledger'] = qualification
    joint = evaluate(public, answer, adapter_checks=checks)
    joint['structure_diagnostic'] = structure_diagnostic(public, joint)
    joint['adapter_checks']=checks
    joint['adapter_evidence']=proof
    joint['scan_task_context']=result['score_card'].get('scan_task_context')
    if error:
        joint['issues'].append({'code': error, 'owner': 'runtime'})
    joint['input_binding'] = {k: public[k] for k in BINDINGS}
    joint['artifact_directory'] = str(directory)
    joint['policy_context'] = {
        'teacher_notes': 'hot-sector and earnings-below-2R not universal confirmed gates',
        'personal_policy': ('saved personal policy and exact review read; external facts not independently verified'
                            if qualification.get('personal_policy_complete') else 'not configured or not valid for this exact frozen input'),
        'qualification_binding': qualification.get('binding'),
        'policy_version': qualification.get('policy_version'),
        'global_capability': 'unknown; personal review cannot certify model or teacher rules',
        'policy_defaults': 'unknown; no qualification inferred from absence'}
    write_json(directory / 'fusion.json', joint)
    # Keep the rule projection separate. A- and every original model grade remain
    # unchanged in the joint ledger; legacy grade enums cannot confer eligibility.
    output = {**result, 'engine': 'vision-rules-v1'}
    # The clean input image belongs to model evidence, not the user analysis view.
    output['chart_path'] = result.get('chart_path')
    output['score_card'] = {**result['score_card'], 'rule_grades': result['grades'],
        'model_review': answer, 'joint_judgement': joint,
        'model_judgement_verified': False, 'teacher_GT_used': False}
    return AnalysisResult.model_validate(output).model_dump()


def structure_diagnostic(public, joint):
    """Recompute local components, separately from original grades/eligibility.

    A validated numeric span is only an assumption, not model quality or source
    approval. Do not copy heuristic grades measured on a different structure.
    """
    skipped = {'status':'not_evaluated', 'notification_eligible':False,
               'production_quality_verified':False, 'teacher_GT_used':False}
    if not joint.get('facts', {}).get('structure_count'):
        return {**skipped, 'reason':'missing_validated_structure_span'}
    if (public.get('mode'), public.get('direction'), public.get('branch')) != ('standard','long','ordinary'):
        return {**skipped, 'reason':'unsupported_mode_direction_or_branch'}
    if public.get('market') not in ('cn','hk','us'):
        return {**skipped, 'reason':'missing_market'}
    import pandas as pd
    from core.analyzer.scorer import diagnose_structure_span
    start, end = joint['original_answer']['segments']['structure']
    ids = {bar['bar_id']:i for i,bar in enumerate(public['bars'])}
    rows = public['bars']
    try:
        times = [datetime.fromisoformat(row['source_time']) for row in rows]
        aware = [stamp.tzinfo is not None for stamp in times]
        if any(aware) and not all(aware):
            raise ValueError('mixed_time_offset')
        index = pd.to_datetime(times, utc=True) if all(aware) else pd.DatetimeIndex(times)
        if all(aware) and public.get('timezone') in ('Asia/Shanghai','Asia/Hong_Kong','America/New_York'):
            index = index.tz_convert(public['timezone'])
        frame = pd.DataFrame([{key.title():row[key] for key in ('open','high','low','close','volume')}
                              for row in rows],index=index)
        diagnostic = diagnose_structure_span(frame, ids[start], ids[end],
                                             direction=public['direction'], market=public['market'])
    except ValueError as exc:
        return {**skipped, 'reason':'invalid_diagnostic_input', 'detail':str(exc)}
    return {**diagnostic, 'status':'conditional_components_computed',
            'input_sha256':public['input_sha256'], 'image_sha256':public['image_sha256'],
            'decision_cutoff':public['decision_cutoff'], 'proposed_bar_ids':[start,end],
            'event_alignment': event_alignment(public, joint['original_answer'], diagnostic),
            'selected_confirmation_diagnostic': selected_confirmation_diagnostic(
                frame, public, joint['original_answer'], ids),
            'used_to_replace_rule_grades':False, 'used_to_change_joint_decision':False}


def selected_confirmation_diagnostic(frame, public, answer, ids):
    """Recompute the proposed event separately from the code-selected event."""
    skipped = dict(status='not_evaluated', notification_eligible=False,
                   production_quality_verified=False, used_to_replace_rule_grades=False,
                   used_to_change_joint_decision=False)
    selected = answer['segments'].get('momentum_confirmation') or []
    if not selected:
        return {**skipped, 'reason':'missing_selected_confirmation'}
    try:
        indices = [ids[bar] for bar in selected]
        if not 1 <= len(indices) <= 3 or indices != list(range(indices[0], indices[-1]+1)):
            raise ValueError('non_contiguous_or_unsupported_confirmation')
        from core.analyzer.scorer import diagnose_confirmation_span
        start, end = answer['segments']['structure']
        diagnostic = diagnose_confirmation_span(frame, ids[start], ids[end],
            indices[0], indices[-1], direction=public['direction'], market=public['market'])
    except (ValueError, KeyError, TypeError) as exc:
        return {**skipped, 'reason':'invalid_selected_confirmation_scope', 'detail':str(exc)}
    return {**diagnostic, 'status':'conditional_confirmation_computed',
            'input_sha256':public['input_sha256'], 'image_sha256':public['image_sha256'],
            'proposed_confirmation_bar_ids':selected,
            'used_to_replace_rule_grades':False, 'used_to_change_joint_decision':False}


def event_alignment(public, answer, diagnostic):
    """Distinguish a different event selection from different quality grades.

    Agreement here is about frozen bar identity only; neither participant is
    certified as a teacher/semantic answer and no eligibility is changed.
    """
    count = len(public['bars'])
    components = diagnostic['components']
    ty = components['ty_result'] or {}
    dn = components['dn_result'] or {}
    a,b,n = (ty.get(k) for k in ('squeeze_start_idx','squeeze_end_idx','squeeze_length'))
    code_ty = ([f'b{a}',f'b{b}'] if all(type(v) is int for v in (a,b,n))
               and 0 <= a <= b < count and n == b-a+1 else None)
    trigger, merged = dn.get('trigger_idx'), dn.get('merged_count')
    code_dn = ([f'b{i}' for i in range(trigger-merged+1, trigger+1)]
               if dn.get('pending') is False and type(trigger) is int
               and type(merged) is int and 1 <= merged <= 3
               and 0 <= trigger-merged+1 <= trigger < count else None)
    segments = answer['segments']
    def compare(proposed, computed):
        status = ('not_provided' if not proposed else 'not_observed_by_code' if computed is None
                  else 'same_bars' if proposed == computed else 'different_bars')
        return {'proposed':proposed, 'computed':computed, 'status':status}
    return {'scope':'bar_identity_only_not_semantic_verification',
            'squeeze':compare(segments.get('squeeze'),code_ty),
            'momentum_confirmation':compare(segments.get('momentum_confirmation'),code_dn),
            'code_squeeze_pending':ty.get('pending'), 'code_momentum_pending':dn.get('pending'),
            'code_intervening_bars':trigger-merged+1-b-1 if code_ty and code_dn else None,
            'code_legacy_gap_to_trigger':ty.get('gap_to_trigger'),
            'gap_definition':'intervening_bars counts bars between TY end and first confirmation; legacy gap_to_trigger is a separate index distance',
            'used_to_change_grades':False, 'used_to_change_joint_decision':False,
            'notification_eligible':False}


def adapter_evidence(result, public):
    """Check actual bound time constraints; do not infer source authenticity/quality."""
    data=result['score_card']['input_evidence']
    checks={'source':'unknown','cutoff':'unknown','closed_bars':'unknown','policy':'unknown',
            'model_evidence_review':'unknown','candidate_policy':'unknown','risk':'unknown','fundamentals':'unknown'}
    proof={'source_integrity': 'met' if sha(data['dataset'])==data['sha256'] else 'not_met',
           'source_integrity_scope':'canonical dataset hash, not provider authenticity',
           'time_qualification':public['time_qualification'], 'per_bar_open_available_at_verified':False}
    if public['time_qualification']!='exchange_local_offset_binding':return checks,proof
    cutoff=datetime.fromisoformat(public['decision_cutoff'])
    times=[datetime.fromisoformat(b['source_time']) for b in public['bars']]
    meta=result['score_card'].get('market_data_provenance') or {}
    if all(t.tzinfo and t<=cutoff for t in times) and times[-1]==cutoff:
        proof['cutoff_scope']='exchange-offset source rows at or before bound last completed-bar label'
        proof['recorded_row_cutoff_consistency']='met'
        if meta.get('source') in ('Sina 60m end-labeled','Yahoo v8 60m start-labeled') and meta.get('provider_time_label') in ('start','end') and meta.get('bar_closed') is True:
            checks['cutoff']='met'
    proof['completion_receipt']=meta
    # Retain provider-observed/end-label receipts without manufacturing missing
    # per-bar open or availability timestamps. They are still separate evidence.
    proof['bar_close_count']=sum('bar_close' in b for b in public['bars'])
    proof['available_at_count']=sum('available_at' in b for b in public['bars'])
    from web.services.source_receipts import verify
    actual,source_proof=verify(meta.get('source_receipt'),public)
    if isinstance(meta.get('source_receipt'),dict):
        checks.update(actual);proof['source_snapshot_verification']=source_proof
    return checks,proof
