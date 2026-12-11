"""Immutable shadow bindings and clean model image; never fetch or infer a branch."""
import copy,hashlib,json
from .intent_research import digest
from .scan_evidence import freeze_scan,adapter_evidence
from .vision_backend import render_clean_png

VERSION='shadow-research-input-v2'
BRANCHES=('key_level_breakout','key_level_pullback_breakout','key_level_pullback_reaction',
          'poc_reliance_breakout','poc_direct_breakout')


def build(conn,dispatch,source,image,*,task_id,direction,algorithm_version):
    body=json.loads(dispatch['request_json']);card=source['score_card']
    dataset=card['input_evidence']['dataset'];dataset_sha=digest(dataset)
    branch=body.get('branch')
    if branch is not None and branch not in BRANCHES:raise ValueError('意图分支未支持该绑定范围')
    parent_id=source.get('source_result_id')
    actual=None
    parent=conn.execute('SELECT * FROM scan_results WHERE id=?',(parent_id,)).fetchone() if parent_id else None
    if parent and (parent['stock_id']!=dispatch['stock_id'] or parent['strategy_mode']!='standard'):raise ValueError('父结果品种或模式不一致')
    parent_task=parent['task_id'] if parent else None
    if parent_task:
        state=conn.execute('SELECT state FROM analysis_tasks WHERE id=?',(parent_task,)).fetchone()
        if not state or state['state']!='completed':raise ValueError('父任务未完成或已取消')
    if parent:
        actual=json.loads(parent['result_json'])
        if digest(actual['score_card']['input_evidence']['dataset'])!=dataset_sha:raise ValueError('父结果行情与导入输入不一致')
        actual_card=actual['score_card']
        if source.get('direction')!=actual.get('direction'):raise ValueError('父结果方向被替换')
        for name in ('market_data_provenance','scan_task_context'):
            if card.get(name)!=actual_card.get(name):raise ValueError('父结果来源或上下文被替换：'+name)
        actual_binding=(actual_card.get('joint_judgement') or {}).get('input_binding') or {}
        if (card.get('joint_judgement') or {}).get('input_binding',{})!=actual_binding:raise ValueError('父模型输入绑定被替换')
        if source['market']!=actual['market'] or source['last_data_time']!=actual['last_data_time'] or source['last_price']!=actual['last_price']:raise ValueError('父结果行情边界被替换')
        from pathlib import Path
        parent_image=Path(parent['chart_path'] or '')
        if not parent_image.is_file() or parent_image.read_bytes()!=image:raise ValueError('原PNG与确切父结果不一致')
    context={'task_id':task_id,'mode':'intent','direction':direction,'branch':branch,
             'evaluation_stage':'entry_review','setup_episode_id':body['setup_episode_id'],
             'algorithm_version':algorithm_version,'rule_version':algorithm_version,
             'selection_source':'explicit research dispatch','full_branch_engine_supported':False}
    context['context_sha256']=digest(context)
    provenance=copy.deepcopy(card.get('market_data_provenance'))
    parent_context=copy.deepcopy(card.get('scan_task_context'))
    model_png=render_clean_png(source,dataset['symbol'])
    derived=copy.deepcopy(source);derived.update(mode='intent',direction=direction)
    derived['score_card']['scan_task_context']=context
    # None is retained when no branch was selected; it is not a model-ready input.
    from web import config
    public,directory=freeze_scan(derived,model_png,config.CHARTS_DIR,
                                task_id=task_id,stage='entry_review',branch=branch)
    checks,proof=adapter_evidence(derived,public)
    missing=[]
    if parent is None:missing.append('exact_parent_result_missing')
    if parent_task is None:missing.append('exact_parent_task_missing')
    if provenance is None or not provenance.get('source_receipt'):missing.append('parent_source_receipt_missing')
    if parent_context is None:missing.append('parent_scope_context_missing')
    if branch is None:missing.append('intent_branch_unselected')
    binding=(card.get('joint_judgement') or {}).get('input_binding') or {}
    if not binding.get('input_sha256'):
        missing.append('parent_model_input_binding_missing')
    else:
        from pathlib import Path
        artifact=(card.get('joint_judgement') or {}).get('artifact_directory')
        path=Path(artifact)/'input.json' if artifact else None
        if not path or not path.is_file():
            missing.append('parent_frozen_public_input_missing')
        else:
            frozen=json.loads(path.read_text())
            if frozen.get('input_sha256')!=binding['input_sha256'] or digest({k:v for k,v in frozen.items() if k!='input_sha256'})!=binding['input_sha256']:raise ValueError('父冻结公开输入SHA不一致')
            if any(frozen.get(k)!=v for k,v in binding.items()):raise ValueError('父冻结公开输入绑定不一致')
            if frozen.get('task_id')!=parent_task or frozen.get('source_sha256')!=dataset_sha:raise ValueError('父任务/行情与原公开输入不一致')
            if frozen.get('image_sha256')!=hashlib.sha256(image).hexdigest():raise ValueError('父公开输入PNG与原PNG不一致')
    from .scan_joint_m35.input import bound_annotation
    supplied=body.get('event_evidence_by_direction') or {}
    if set(supplied)-set(body['directions']):raise ValueError('事件证据方向不属于本分发')
    annotation=bound_annotation(supplied.get(direction),mode='intent',direction=direction,branch=branch,source_sha=dataset_sha)
    parent_annotation=None
    parent_direction=source.get('direction') or (parent_context or {}).get('direction')
    if body.get('parent_event_evidence') is not None:
        parent_direction=source.get('direction') or (parent_context or {}).get('direction')
        value=body['parent_event_evidence']
        parent_annotation=bound_annotation(value,mode='standard',direction=parent_direction,branch=value['branch'],source_sha=dataset_sha)
    payload={'input_version':VERSION,'task_id':task_id,'strategy_mode':'intent','direction':direction,
             'branch':branch,'setup_episode_id':body['setup_episode_id'],'algorithm_version':algorithm_version,
             'parent_original_direction':parent_direction,
             'parent_event_evidence':parent_annotation,'parent_event_evidence_sha256':digest(parent_annotation) if parent_annotation is not None else None,
             'event_evidence':annotation,'event_evidence_sha256':digest(annotation) if annotation is not None else None,
             'dispatch_id':dispatch['id'],'symbol':dataset['symbol'],'market':source['market'],
             'source_engine':source.get('engine') or card.get('analysis_metadata',{}).get('engine'),
             'dataset':copy.deepcopy(dataset),'source_input_sha256':dataset_sha,
             'source_result_id':parent_id,'parent_task_id':parent_task,
             'parent_result_sha256':digest(actual) if actual is not None else None,
             'parent_model_input_sha256':binding.get('input_sha256'),
             'last_data_time':source['last_data_time'],'bar_cutoff':dataset['cutoff'],
             'evaluation_cutoff':(provenance or {}).get('source_receipt',{}).get('evaluation_cutoff') if (provenance or {}).get('source_receipt') else None,
             'last_price':source['last_price'],'market_data_provenance':provenance,
             'parent_scope_context':parent_context,'task_context':context,
             'original_chart_sha256':hashlib.sha256(image).hexdigest(),
             'model_chart_sha256':hashlib.sha256(model_png).hexdigest(),
             'model_image_origin':'same frozen OHLCV with empty ScoreCard; no parent ratings/answers',
             'source_verification_input':public,'model_public_input':public if branch else None,
             'model_input_ready':not missing and all(checks[k]=='met' for k in ('source','cutoff','closed_bars')),
             'source_checks_at_freeze':checks,'source_proof_at_freeze':proof,'missing_evidence':missing,
             'artifact_directory':str(directory),'quality_verified':False,'notification_eligible':False}
    return payload,model_png


def verify(task,payload):
    if payload.get('input_version')!=VERSION:raise ValueError('影子输入版本不支持')
    for field in ('task_id','direction','setup_episode_id','algorithm_version','dispatch_id','strategy_mode'):
        column={'task_id':'id','algorithm_version':'policy_version'}.get(field,field)
        if payload.get(field)!=task[column]:raise ValueError('影子任务身份绑定不一致：'+field)
    if payload.get('parent_event_evidence') is not None:
        from .scan_joint_m35.input import bound_annotation
        value=payload['parent_event_evidence']
        bound_annotation(value,mode='standard',direction=payload.get('parent_original_direction'),branch=value['branch'],source_sha=payload['source_input_sha256'])
        if digest(value)!=payload.get('parent_event_evidence_sha256'):raise ValueError('冻结父模式事件证据SHA不一致')
    if payload.get('event_evidence') is not None:
        from .scan_joint_m35.input import bound_annotation
        bound_annotation(payload['event_evidence'],mode=payload['strategy_mode'],direction=payload['direction'],branch=payload['branch'],source_sha=payload['source_input_sha256'])
        if digest(payload['event_evidence'])!=payload.get('event_evidence_sha256'):raise ValueError('冻结事件证据SHA不一致')
    context=payload['task_context']
    if context.get('context_sha256')!=digest({k:v for k,v in context.items() if k!='context_sha256'}):raise ValueError('影子范围SHA不一致')
    for key in ('task_id','direction','branch','setup_episode_id','algorithm_version'):
        if context.get(key)!=payload.get(key):raise ValueError('影子范围绑定不一致')
    if hashlib.sha256(task['chart_png']).hexdigest()!=payload['original_chart_sha256']:raise ValueError('父PNG绑定不一致')
    if not task.get('model_chart_png') or hashlib.sha256(task['model_chart_png']).hexdigest()!=payload['model_chart_sha256'] or task.get('model_chart_sha256')!=payload['model_chart_sha256']:raise ValueError('干净模型PNG绑定不一致')
    if digest(payload['dataset'])!=payload['source_input_sha256']:raise ValueError('父行情SHA绑定不一致')
    public=payload['source_verification_input']
    if public['task_id']!=task['id'] or public['direction']!=task['direction'] or public['mode']!='intent' or public.get('branch')!=payload['branch']:raise ValueError('模型输入范围不一致')
    if public['input_sha256']!=digest({k:v for k,v in public.items() if k!='input_sha256'}):raise ValueError('公开输入SHA不一致')
    if public['image_sha256']!=payload['model_chart_sha256'] or public['source_sha256']!=payload['source_input_sha256']:raise ValueError('公开输入图片或行情SHA不一致')
    if payload['model_public_input'] is not None and payload['model_public_input']!=public:raise ValueError('模型输入与来源核验输入不一致')
    from .source_receipts import verify as verify_source
    receipt=(payload.get('market_data_provenance') or {}).get('source_receipt')
    checks,proof=verify_source(receipt,public)
    return {'input_version':VERSION,'binding_verified':True,'source_checks':checks,'source_proof':proof,
            'missing_evidence':payload['missing_evidence'],'model_input_ready':bool(payload['branch']) and not payload['missing_evidence'] and all(v=='met' for v in checks.values()),
            'full_branch_engine_supported':False,'quality_verified':False,'notification_eligible':False}
