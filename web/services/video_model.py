"""Serial local video extraction. Default frozen; no GT or trading side effects."""
from string import Template
import base64
import hashlib
import importlib.util
import json
import math
import time
import os
from pathlib import Path
import sqlite3
import threading
import uuid
import tempfile
import fcntl
from urllib.parse import urlparse
import requests
from web.services.video_contract import review_contract_errors, item_checks, context_contract_errors, context_review_report
from web.services.video_transport import receive_sse, receive_json, capacity_hint
from web.services.video_compact import expand_compact

CONTRACT = Path('/Users/stone/Documents/Work/交易体系研究/研究成果/本地模型视频提炼接口合同.json')
CHECKER = Path('/Users/stone/Code/local-llm-benchmark/scripts/video_evidence/check_model_extraction.py')
DEFAULTS={'base_url':'http://127.0.0.1:18083/v1','model_name':'','execution_enabled':False,
          'read_timeout_seconds':900,'request_deadline_seconds':1800,'transport_protocol':'json_v1','output_schema_version':'v4',
          'max_tokens':4096,'thinking_budget':None,'temperature':0.,'max_frames':16,'enable_thinking':True}
OUTPUT_SCHEMA = Path(__file__).parents[1]/'schemas'/'video_extraction.json'
LOCAL_CONTRACT = OUTPUT_SCHEMA.with_name('video_extraction_contract.json')


def local_url(value):
    u=urlparse(value)
    if u.scheme not in ('http','https') or u.hostname not in ('127.0.0.1','localhost','::1') or u.username or u.password or u.query or u.fragment:
        raise ValueError('模型地址必须是不含凭据的本地HTTP地址')
    try:u.port
    except ValueError:raise ValueError('模型端口无效') from None
    if u.path.rstrip('/') not in ('','/v1'):raise ValueError('模型地址路径只支持空路径或/v1')
    return value.rstrip('/')+('/v1' if not u.path.rstrip('/') else '')


def frozen():
    # Changed only after an explicit comparison-completed handoff, never by the Web toggle.
    return os.environ.get('ZQ_VIDEO_MODEL_COMPARISON_FROZEN','1')!='0'


def read_runtime_metrics(client, base_url):
    """Read-only telemetry; unavailable telemetry never proves an effective mode."""
    try:
        response=client.get(local_url(base_url).removesuffix('/v1')+'/metrics',timeout=(3,3),allow_redirects=False)
        if response.status_code!=200:return None
        data=response.json()
        return data if isinstance(data,dict) and isinstance(data.get('summary'),dict) else None
    except (requests.RequestException,ValueError,TypeError):return None


def runtime_observation(requested, before, after, started, ended, model, usage):
    result={'requested_thinking':requested,'effective_thinking':None,'consistency':'unverified',
            'reason':'未取得可归属本次请求的服务状态；不能从开关或reasoning token数推断',
            'metrics_before':before,'metrics_after':after}
    if not before or not after:return result
    first=before.get('summary',{});last=after.get('summary',{});latest=after.get('latest')
    if not isinstance(latest,dict):return result
    try:
        attributable=(first['in_flight']==0 and last['in_flight']==0 and
            last['requests_started']==first['requests_started']+1 and
            last['requests_completed']==first['requests_completed']+1 and
            started<=latest['timestamp_unix']<=ended and latest['model']==model and
            latest['endpoint']=='/chat/completions' and
            latest['prompt_tokens']==usage['prompt_tokens'] and latest['completion_tokens']==usage['completion_tokens'])
    except (KeyError,TypeError):return result
    if attributable and type(latest.get('thinking_enabled')) is bool:
        effective=latest['thinking_enabled'];result.update(effective_thinking=effective,
            consistency='matched' if requested==effective else 'mismatch',reason='服务计数、时间、模型与usage匹配本次请求')
    return result


def output_shape_errors(value, schema, path='output', root=None):
    """Validate the type/required/enum/const/anyOf subset used by our local schema."""
    errors=[]
    root=root or schema
    if '$ref' in schema:
        ref=schema['$ref']
        if not ref.startswith('#/$defs/') or ref.split('/')[-1] not in root.get('$defs',{}):return [path+': unsupported schema ref']
        errors.extend(output_shape_errors(value,root['$defs'][ref.split('/')[-1]],path,root))
    if 'anyOf' in schema and not any(not output_shape_errors(value,branch,path,root) for branch in schema['anyOf']):errors.append(path+': invalid shape')
    for branch in schema.get('allOf',[]):errors.extend(output_shape_errors(value,branch,path,root))
    if 'const' in schema and (type(value) is not type(schema['const']) or value!=schema['const']):errors.append(path+': invalid constant')
    if 'enum' in schema and value not in schema['enum']:errors.append(path+': invalid enum')
    kinds=schema.get('type',[]);kinds=[kinds] if isinstance(kinds,str) else kinds
    matches={'null':value is None,'string':isinstance(value,str),'array':isinstance(value,list),'object':isinstance(value,dict),'integer':type(value) is int}
    if kinds and not any(matches.get(kind,False) for kind in kinds):return errors+[path+': invalid type']
    if isinstance(value,str) and len(value)<schema.get('minLength',0):errors.append(path+': empty string')
    if isinstance(value,dict):
        if schema.get('additionalProperties') is False:
            for key in value.keys()-schema.get('properties',{}).keys():errors.append(path+'.'+key+': unexpected field')
        for key in schema.get('required',[]):
            if key not in value:errors.append(path+'.'+key+': missing')
        for key,child in schema.get('properties',{}).items():
            if key in value:errors.extend(output_shape_errors(value[key],child,path+'.'+key,root))
    if isinstance(value,list):
        if len(value)<schema.get('minItems',0):errors.append(path+': too few items')
        if 'items' in schema:
            for i,item in enumerate(value):errors.extend(output_shape_errors(item,schema['items'],path+'['+str(i)+']',root))
    return errors


class ModelQueue:
    def __init__(self, video_store):
        self.store=video_store;self.thread=None
        with self.store.connect() as c:
            columns={r['name'] for r in c.execute('PRAGMA table_info(model_jobs)')}
            for name,definition in {'attempts':'INTEGER DEFAULT 0','error':'TEXT','artifact_dir':'TEXT','remote_completion_state':"TEXT DEFAULT 'not_sent'",'remote_idle_confirmed':'INTEGER DEFAULT 0'}.items():
                if name not in columns:c.execute('ALTER TABLE model_jobs ADD COLUMN '+name+' '+definition)
            c.execute('''CREATE TABLE IF NOT EXISTS model_attempts(id TEXT PRIMARY KEY,job_id TEXT NOT NULL,
                      artifact_dir TEXT NOT NULL,status TEXT NOT NULL,error TEXT,created TEXT DEFAULT CURRENT_TIMESTAMP)''')
            c.execute('INSERT OR IGNORE INTO settings VALUES (?,?)',('model_config',json.dumps(DEFAULTS)))
    def settings(self):
        with self.store.connect() as c:cfg={**DEFAULTS,**json.loads(c.execute("SELECT value FROM settings WHERE key='model_config'").fetchone()[0])}
        return {**cfg,'comparison_frozen':frozen(),'can_execute':not frozen() and cfg['execution_enabled'],
                'actual_model_quality_verified':False,'qualified_GT_count':0,'max_concurrent_requests':1,'capacity_hint':capacity_hint(cfg)}
    def configure(self, values):
        if not values.keys()<=DEFAULTS.keys():raise ValueError('未知模型配置项')
        cfg={k:v for k,v in self.settings().items() if k in DEFAULTS};cfg.update(values)
        cfg['base_url']=local_url(cfg['base_url'])
        if type(cfg['execution_enabled']) is not bool or type(cfg['enable_thinking']) is not bool:raise ValueError('执行/思考开关必须为布尔值')
        if cfg['execution_enabled'] and frozen():raise ValueError('模型比较尚未解除冻结，不能开启执行')
        if type(cfg['read_timeout_seconds']) is not int or not 60<=cfg['read_timeout_seconds']<=1800:raise ValueError('读取超时须为60–1800秒')
        if type(cfg['request_deadline_seconds']) is not int or not 60<=cfg['request_deadline_seconds']<=3600:raise ValueError('总请求期限须为60–3600秒')
        if cfg['transport_protocol'] not in ('json_v1','sse_v1'):raise ValueError('未知传输协议')
        if cfg['output_schema_version'] not in ('v4','v5'):raise ValueError('未知输出合同版本')
        if type(cfg['max_frames']) is not int or not 0<=cfg['max_frames']<=32:raise ValueError('图像数量必须在0–32之间')
        if type(cfg['max_tokens']) is not int or not 256<=cfg['max_tokens']<=8192:raise ValueError('输出token上限须在256–8192之间')
        budget=cfg['thinking_budget']
        if budget is not None and (type(budget) is not int or not 1<=budget<cfg['max_tokens']):
            raise ValueError('思考预算须留空或为小于总输出上限的正整数')
        if type(cfg['temperature']) not in (float,int) or not math.isfinite(cfg['temperature']) or not 0<=cfg['temperature']<=1:raise ValueError('temperature须在0–1之间')
        if not isinstance(cfg['model_name'],str) or len(cfg['model_name'])>512:raise ValueError('模型名称无效')
        if cfg['execution_enabled'] and not cfg['model_name'].strip():raise ValueError('先填写已部署的模型名称')
        with self.store.connect() as c:c.execute("UPDATE settings SET value=? WHERE key='model_config'",(json.dumps(cfg),))
        return self.settings()
    def list(self):
        with self.store.connect() as c:return [dict(r) for r in c.execute('SELECT * FROM model_jobs ORDER BY rowid DESC LIMIT 500')]
    def get(self, ident):
        with self.store.connect() as c:
            r=c.execute('SELECT * FROM model_jobs WHERE id=?',(ident,)).fetchone()
            if not r:raise KeyError(ident)
            r=dict(r);r['attempt_history']=[dict(a) for a in c.execute('SELECT * FROM model_attempts WHERE job_id=? ORDER BY rowid',(ident,))]
        return r
    def enqueue(self, video_id, bundle_path):
        row=self.store.get(video_id);bundle=Path(bundle_path).resolve()
        data=json.loads(bundle.read_text());self.store.verify_output(bundle.parent,row['sha256'],*data['interval_seconds'])
        raw=bundle.read_bytes();sha=hashlib.sha256(raw).hexdigest()
        with self.store.connect() as c:
            c.execute('INSERT OR IGNORE INTO model_jobs(id,video_id,bundle_sha256,bundle_path,status,missing_evidence) VALUES(?,?,?,?,?,?)',
                      (uuid.uuid4().hex,video_id,sha,str(bundle),'paused',json.dumps(data['review_required'],ensure_ascii=False)))
            ident=c.execute('SELECT id FROM model_jobs WHERE video_id=? AND bundle_sha256=?',(video_id,sha)).fetchone()['id']
        return self.get(ident)
    def guard(self):
        cfg=self.settings()
        if cfg['comparison_frozen']:raise ValueError('比较服务仍冻结，本次未发送任何模型请求')
        if not cfg['execution_enabled']:raise ValueError('模型执行开关关闭，本次未发送任何模型请求')
        if not cfg['model_name'].strip():raise ValueError('未配置实际模型名称')
        local_url(cfg['base_url']);return cfg
    def execute(self, ident, confirm_remote_idle=False):
        self.guard();job=self.get(ident)
        with self.store.connect() as c:
            unknown=c.execute("SELECT id FROM model_jobs WHERE remote_completion_state='unknown_remote_completion' AND remote_idle_confirmed=0 LIMIT 1").fetchone()
            if unknown:
                if unknown['id']!=ident or job['status'] not in ('failed','interrupted') or confirm_remote_idle is not True:
                    raise ValueError('客户端超时或中断不证明服务端已结束；请先确认原服务空闲，再确认重试该任务。本队列后续请求已暂停')
                c.execute("UPDATE model_jobs SET remote_idle_confirmed=1 WHERE id=?",(ident,))
                job_dir=Path(job['artifact_dir']) if job['artifact_dir'] else None
                if job_dir and job_dir.is_dir():
                    (job_dir/'operator-idle-confirmation.json').write_text(json.dumps({'confirmed_by_operator':True,'server_completion_verified':False,'job_id':ident}))
        with self.store.connect() as c:
            count=c.execute("UPDATE model_jobs SET status='queued',error=NULL WHERE id=? AND status IN ('paused','failed','rejected','interrupted')",(ident,)).rowcount
        if not count:raise ValueError('该任务已排队、正在运行或已完成；不会重复执行')
        return self.get(ident)
    def pause(self, ident):
        self.get(ident)
        with self.store.connect() as c:
            if not c.execute("UPDATE model_jobs SET status='paused' WHERE id=? AND status IN ('queued','paused')",(ident,)).rowcount:
                raise ValueError('只能暂停尚未开始的任务；正在请求的任务保留实际响应')
        return self.get(ident)
    def prepare(self, ident):
        """Freeze a new request preview without queueing, executing or changing attempts."""
        job=self.get(ident);out=self.store.db.parent/'video-model-previews'/ident/uuid.uuid4().hex
        out.mkdir(parents=True,exist_ok=False)
        payload,supplied=self.payload(job,self.settings(),out)
        return {'job_id':ident,'preview_dir':str(out),'parameters':json.loads((out/'parameters.json').read_text()),
                'output_schema':json.loads((out/'output-schema.json').read_text()),'provided_frames':len(supplied['provided_frames']),
                'segments':len(supplied['segments']),'model_requests_sent':0,'job_status':job['status'],'attempts':job['attempts'],
                'runtime-observation':{'requested_thinking':payload['enable_thinking'],'effective_thinking':None,'consistency':'not_sent',
                    'requested_thinking_budget':payload['thinking_budget'],'requested_max_tokens':payload['max_tokens'],
                    'effective_thinking_budget':None,'thinking_budget_verification':'not_sent'}}
    def payload(self, job, cfg, out):
        row=self.store.get(job['video_id']);bundle=Path(job['bundle_path']);raw=bundle.read_bytes()
        if hashlib.sha256(raw).hexdigest()!=job['bundle_sha256']:raise ValueError('输入bundle在排队后改变，拒绝调用')
        evidence=json.loads(raw)
        self.store.verify_output(bundle.parent,row['sha256'],*evidence['interval_seconds'])
        a,b=evidence['interval_seconds'];segments=evidence['transcript']['segments'];seen=set()
        for segment in segments:
            line=segment['source_line'];start=segment['start'];end=segment['end']
            if type(line) is not int or line in seen or not all(math.isfinite(t) for t in (start,end)) or not a<=start<=end<=b or not isinstance(segment['text'],str):
                raise ValueError('转写来源编号或时间范围无效')
            seen.add(line)
        frames=evidence.get('frames',[]);provided=[];images=[]
        for i,f in enumerate(frames[:cfg['max_frames']]):
            p=Path(f['path']).resolve()
            image_bytes=p.read_bytes() if p.is_relative_to(bundle.parent.resolve()) else b''
            if not a<=f['time_seconds']<b or not p.is_relative_to(bundle.parent.resolve()) or hashlib.sha256(image_bytes).hexdigest()!=f['sha256']:
                raise ValueError('输入画面路径或SHA不匹配')
            provided.append({'frame_id':i,'actual_seconds':f['time_seconds'],'sha256':f['sha256'],'path':str(p)})
            media='image/png' if p.suffix.lower()=='.png' else 'image/jpeg'
            images.append({'type':'image_url','image_url':{'url':'data:'+media+';base64,'+base64.b64encode(image_bytes).decode()}})
        input_data={'source_kind':row['source_kind'],'video_sha256':row['sha256'],'bundle_sha256':job['bundle_sha256'],
            'interval_seconds':evidence['interval_seconds'],'segments':evidence['transcript']['segments'],
            'provided_frames':provided,'omitted_frame_ids':list(range(len(provided),len(frames))),
            'visual_not_observed':not provided,'asr_provenance':evidence.get('asr_provenance'),
            'teacher_identity_verified':False,'audio_reviewed':False,'semantic_reviewed':False,
            'frame_association_kind':'nearest_timestamp_only_not_verified_contemporaneous',
            'segment_frame_offsets':[{'source_line':s['source_line'],'nearest_provided_frame_id':min(provided,key=lambda f:abs(f['actual_seconds']-s['start']))['frame_id'],
                'delta_from_segment_start_seconds':min(provided,key=lambda f:abs(f['actual_seconds']-s['start']))['actual_seconds']-s['start']} for s in segments] if provided else [],
            'input_revision':evidence.get('input_revision'),'review_required':evidence['review_required']}
        source_contract_bytes=CONTRACT.read_bytes();json.loads(source_contract_bytes)
        contract_bytes=LOCAL_CONTRACT.read_bytes();contract=json.loads(contract_bytes)
        if cfg['output_schema_version']=='v5':
            schema_path=OUTPUT_SCHEMA.with_name('video_extraction_v5.json');contract_bytes=LOCAL_CONTRACT.with_name('video_extraction_contract_v5.json').read_bytes();contract=json.loads(contract_bytes)
        else:schema_path=OUTPUT_SCHEMA
        schema_bytes=schema_path.read_bytes();schema=json.loads(schema_bytes)
        input_data['output_schema_id']=schema['$id']
        instructions = schema_path.with_name(f"video_{cfg['output_schema_version']}_instructions.txt")
        system_prompt = Template(instructions.read_text(encoding='utf-8').rstrip()).substitute(
            contract=json.dumps(contract, ensure_ascii=False), schema=json.dumps(schema, ensure_ascii=False))
        (out/'input-bundle.json').write_bytes(raw)
        (out/'input-manifest.json').write_text(json.dumps(input_data,ensure_ascii=False,indent=2))
        (out/'contract.json').write_bytes(contract_bytes)
        (out/'source-contract.json').write_bytes(source_contract_bytes)
        (out/'output-schema.json').write_bytes(schema_bytes)
        content=[{'type':'text','text':json.dumps(input_data,ensure_ascii=False)},*images]
        payload={'model':cfg['model_name'],'messages':[{'role':'system','content':system_prompt},{'role':'user','content':content}],
                 'temperature':cfg['temperature'],'max_tokens':cfg['max_tokens'],'stream':cfg['transport_protocol']=='sse_v1',
                 'enable_thinking':cfg['enable_thinking'],'thinking_budget':cfg['thinking_budget']}
        if payload['stream']:payload['stream_options']={'include_usage':True}
        encoded=json.dumps(payload,ensure_ascii=False).encode()
        (out/'request.json').write_bytes(encoded)
        (out/'parameters.json').write_text(json.dumps({**cfg,'prompt_sha256':hashlib.sha256(system_prompt.encode()).hexdigest(),
            'thinking_protocol':'mlx_vlm_top_level_enable_thinking','effective_thinking':None,
            'budget_protocol':'mlx_vlm_top_level_thinking_budget_shared_max_tokens',
            'output_schema_sha256':hashlib.sha256(schema_bytes).hexdigest(),'output_schema_id':schema['$id'],
            'request_sha256':hashlib.sha256(encoded).hexdigest(),'bundle_sha256':job['bundle_sha256'],
            'contract_sha256':hashlib.sha256(contract_bytes).hexdigest(),'contract_id':contract['schema'],
            'source_contract_sha256':hashlib.sha256(source_contract_bytes).hexdigest(),'wire_protocol':'openai-sse-v1' if payload['stream'] else 'openai-json-v1','capacity_hint':capacity_hint(cfg),'protocol_comparison':'SSE and JSON requests are different protocols; do not equate with frozen legacy requests'},ensure_ascii=False,indent=2))
        return payload,input_data
    def validate(self, job, proposal, supplied, output_schema=None):
        original=proposal;version=supplied.get('output_schema_id');compact_errors=[]
        if version=='local-video-extraction-v5':
            proposal,compact_errors=expand_compact(original)
            segments={s['source_line']:s['text'] for s in supplied['segments']}
            for i,e in enumerate(original.get('evidence',[]) if isinstance(original,dict) and isinstance(original.get('evidence'),list) else []):
                if isinstance(e,dict) and (type(e.get('source_line')) is not int or e['source_line'] not in segments or not isinstance(e.get('quote'),str) or not e['quote'] or e['quote'] not in segments[e['source_line']]):compact_errors.append(f'output.evidence[{i}]: quote not found on bound source_line')
        spec=importlib.util.spec_from_file_location('model_extraction_checker',CHECKER)
        checker=importlib.util.module_from_spec(spec);spec.loader.exec_module(checker)
        result=checker.check(Path(job['bundle_path']),proposal)
        errors=result['errors'];errors.extend(compact_errors)
        version=supplied.get('output_schema_id')
        if version in ('local-video-extraction-v2','local-video-extraction-v3','local-video-extraction-v4','local-video-extraction-v5'):
            default_schema=OUTPUT_SCHEMA if version.endswith('v4') else OUTPUT_SCHEMA.with_name('video_extraction_'+version.rsplit('-',1)[1]+'.json')
            frozen_schema=output_schema or json.loads(default_schema.read_text())
            if frozen_schema.get('$id')!=version:errors.append('output schema version mismatch')
            else:errors.extend(output_shape_errors(original,frozen_schema))
        if version in ('local-video-extraction-v3','local-video-extraction-v4','local-video-extraction-v5'):errors.extend(review_contract_errors(proposal,supplied))
        if version in ('local-video-extraction-v4','local-video-extraction-v5'):errors.extend(context_contract_errors(proposal,supplied))
        if isinstance(proposal,dict):
            for name in ('unresolved_terms','processing_errors'):
                if not isinstance(proposal.get(name),list):errors.append(name+': required array')
            if proposal.get('processing_errors'):errors.append('model reported processing errors')
            for key in ('qualified_gt','semantic_reviewed','audio_reviewed'):
                if proposal.get(key):errors.append(key+': cannot self-certify')
            lines={s['source_line'] for s in supplied['segments']};ids={f['frame_id'] for f in supplied['provided_frames']}
            for group in ('valuable_views','gt_candidates'):
                for i,item in enumerate(proposal.get(group,[]) if isinstance(proposal.get(group),list) else []):
                    if not isinstance(item,dict):continue
                    prefix=group+'['+str(i)+']'
                    if item.get('review_status','pending')!='pending':errors.append(prefix+': review_status must remain pending')
                    if item.get('speaker_identity','unknown') not in (None,'unknown'):errors.append(prefix+': speaker identity unverified')
                    refs=item.get('source_lines',[]);frames=item.get('frame_ids',[])
                    if isinstance(refs,list) and any(type(x) is not int or x not in lines for x in refs):errors.append(prefix+': source_line not supplied')
                    if isinstance(frames,list) and any(type(x) is not int or x not in ids for x in frames):errors.append(prefix+': frame_id not supplied')
                    if supplied['visual_not_observed'] and item.get('evidence_kind')=='visual_observation':errors.append(prefix+': visual_not_observed')
                    if group=='valuable_views':
                        if not isinstance(item.get('claim'),str) or not item['claim'].strip():errors.append(prefix+': claim missing')
                        if 'evidence_kind' not in item:errors.append(prefix+': evidence_kind missing')
                        elif item['evidence_kind'] not in ('explicit_utterance','visual_observation','model_interpretation'):errors.append(prefix+': evidence_kind invalid (expected explicit_utterance / visual_observation / model_interpretation)')
                    else:
                        role=item.get('utterance_role');roles=('actual_verdict','conditional_plan','general_rule','hypothetical_example','student_quote','unknown')
                        if role not in roles:errors.append(prefix+': utterance_role required')
                        if item.get('possible_verdict') not in ('allow','reject','wait','attention_only','unknown'):errors.append(prefix+': invalid verdict')
                        if role!='actual_verdict' and item.get('possible_verdict') in ('allow','reject'):errors.append(prefix+': no actual verdict')
                        if role=='actual_verdict' and (not refs or not item.get('exact_source_quotes')):errors.append(prefix+': actual verdict needs ASR quote')
                        if item.get('qualified_gt') is not False or item.get('answer_isolation_verified') is not False:errors.append(prefix+': qualification flags must be explicit false')
                        if not isinstance(item.get('missing_evidence'),list):errors.append(prefix+': missing_evidence required')
                        if any(item.get(k) is not None for k in ('decision_cutoff','market_alignment','episode_group')):errors.append(prefix+': unavailable alignment must remain null')
                    if version in ('local-video-extraction-v2','local-video-extraction-v3','local-video-extraction-v4','local-video-extraction-v5'):
                        for field in ('source_context','condition_or_exception'):
                            if field not in item:errors.append(prefix+': '+field+' missing')
                            elif item[field] is not None and not isinstance(item[field],str):errors.append(prefix+': '+field+' invalid')
                        if group=='gt_candidates':
                            if 'timeframe' not in item or 'timeframe_evidence' not in item:errors.append(prefix+': timeframe and timeframe_evidence required')
                            elif item['timeframe'] is not None:
                                evidence=item['timeframe_evidence']
                                if not isinstance(item['timeframe'],str) or not isinstance(evidence,dict) or not isinstance(evidence.get('quote'),str) or not evidence['quote'].strip():errors.append(prefix+': timeframe evidence missing or invalid')
                                else:
                                    sr=evidence.get('source_lines');fr=evidence.get('frame_ids')
                                    if not isinstance(sr,list) or not isinstance(fr,list) or not(sr or fr) or any(type(x) is not int or x not in lines for x in sr) or any(type(x) is not int or x not in ids for x in fr):errors.append(prefix+': timeframe evidence reference invalid')
                                    elif sr and not fr and not any(evidence['quote'] in s['text'] for s in supplied['segments'] if s['source_line'] in sr):errors.append(prefix+': timeframe evidence quote not found')
                            elif item['timeframe_evidence'] is not None:errors.append(prefix+': timeframe evidence without timeframe')
        result.update(checker_sha256=hashlib.sha256(CHECKER.read_bytes()).hexdigest(),citation_check_pass=not errors,provided_frame_ids=sorted(f['frame_id'] for f in supplied['provided_frames']),
                      visual_not_observed=supplied['visual_not_observed'],semantic_reviewed=False,audio_reviewed=False,qualified_GT_count=0)
        result['item_checks']=item_checks(proposal,errors)
        result['overall_semantic_acceptance']=False
        result['context_review']=context_review_report(proposal,supplied)
        result['local_contract_checker_sha256']=hashlib.sha256(Path(__file__).with_name('video_contract.py').read_bytes()).hexdigest()
        return result
    def context_review(self, ident):
        """Read frozen context without executing or rewriting an attempt."""
        data=self.artifacts(ident);job=data['job'];out=Path(job['artifact_dir']) if job.get('artifact_dir') else None
        proposal=data.get('proposal-expanded',data.get('proposal',{}));bundle=out/'input-bundle.json' if out else Path(job['bundle_path'])
        raw=bundle.read_bytes();sha=hashlib.sha256(raw).hexdigest()
        if sha!=job['bundle_sha256']:raise ValueError('上下文来源指纹不匹配，拒绝展示为原始证据')
        evidence=json.loads(raw);supplied={'segments':evidence['transcript']['segments']}
        report=context_review_report(proposal,supplied)
        report.update(job_id=ident,job_status=job['status'],attempts=job['attempts'],source_bundle_sha256=sha,read_only=True,historical_response_modified=False)
        return report
    def tick(self):
        try:cfg=self.guard()
        except ValueError:return False
        parsed=urlparse(cfg['base_url']);port=parsed.port or (443 if parsed.scheme=='https' else 80)
        # All local Web workers share a per-port nonblocking advisory lock.
        with (Path(tempfile.gettempdir())/('zq-video-model-port-'+str(port)+'.lock')).open('a') as lock:
            try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except BlockingIOError:return False
            try:return self._tick()
            finally:fcntl.flock(lock,fcntl.LOCK_UN)
    def _tick(self):
        from contextlib import ExitStack
        with ExitStack() as admission:
            return self._tick_admitted(admission)

    def _tick_admitted(self,admission):
        try:cfg=self.guard()
        except ValueError:return False
        with self.store.connect() as c:
            c.execute('BEGIN IMMEDIATE')
            if c.execute("SELECT 1 FROM model_jobs WHERE status='running' OR (remote_completion_state='unknown_remote_completion' AND remote_idle_confirmed=0) LIMIT 1").fetchone():return False
            job=c.execute("SELECT * FROM model_jobs WHERE status='queued' ORDER BY rowid LIMIT 1").fetchone()
            if not job:return False
            job=dict(job);out=self.store.db.parent/'video-model-artifacts'/job['id']/uuid.uuid4().hex
            c.execute("UPDATE model_jobs SET status='running',attempts=attempts+1,error=NULL,remote_completion_state='not_sent',remote_idle_confirmed=0,artifact_dir=? WHERE id=?",(str(out),job['id']))
            attempt=uuid.uuid4().hex;c.execute("INSERT INTO model_attempts(id,job_id,artifact_dir,status) VALUES(?,?,?,'running')",(attempt,job['id'],str(out)))
        status='failed';error=None;remote_state='not_sent'
        try:
            out.mkdir(parents=True,exist_ok=False)
            payload,supplied=self.payload(job,cfg,out)
            (out/'runtime-observation.json').write_text(json.dumps({
                'requested_thinking':payload['enable_thinking'],'effective_thinking':None,'consistency':'unverified',
                'reason':'尚未取得可归属本次请求的服务状态',
                'requested_thinking_budget':payload['thinking_budget'],'requested_max_tokens':payload['max_tokens'],
                'effective_thinking_budget':None,'thinking_budget_verification':'unverified'},ensure_ascii=False,indent=2))
            # Recheck the freeze and switch immediately before any network request.
            self.guard()
            if self.store.stop_event.is_set():
                status='interrupted'
                raise ValueError('服务关闭，尚未提交模型请求')
            from web.services.scan_model_gate import reserve
            admission.enter_context(reserve(local_url(cfg['base_url'])+'/chat/completions',payload,out,
                consumer='video',identity={'request_id':attempt,'task_id':job['id'],'input_sha256':job['bundle_sha256']}))
            with requests.Session() as client:
                client.trust_env=False
                before_metrics=read_runtime_metrics(client,cfg['base_url'])
                self.guard()
                remote_state='unknown_remote_completion'
                with self.store.connect() as c:c.execute("UPDATE model_jobs SET remote_completion_state=? WHERE id=?",(remote_state,job['id']))
                request_started=time.monotonic()
                request_started_unix=time.time()
                if payload['stream']:
                    response=client.post(local_url(cfg['base_url'])+'/chat/completions',json=payload,timeout=(10,min(cfg['read_timeout_seconds'],cfg['request_deadline_seconds'])),allow_redirects=False,stream=True)
                    (out/'http.json').write_text(json.dumps({'status':response.status_code,'url':local_url(cfg['base_url'])+'/chat/completions','protocol':'openai-sse-v1','elapsed_until_headers_seconds':time.monotonic()-request_started},indent=2))
                    try:
                        if not 200<=response.status_code<300:
                            (out/'response.raw').write_bytes(response.content);remote_state='http_error_response';raise ValueError('本地模型HTTP失败：'+str(response.status_code))
                        raw=receive_sse(response,out,request_started+cfg['request_deadline_seconds'])
                        remote_state='server_finished' if raw['choices'][0]['finish_reason'] in ('stop','length','content_filter') else 'unknown_remote_completion'
                    finally:response.close()
                else:
                    response=client.post(local_url(cfg['base_url'])+'/chat/completions',json=payload,timeout=(10,min(cfg['read_timeout_seconds'],cfg['request_deadline_seconds'])),allow_redirects=False,stream=True)
                    (out/'http.json').write_text(json.dumps({'status':response.status_code,'url':local_url(cfg['base_url'])+'/chat/completions','protocol':'openai-json-v1','body_complete':False,'elapsed_until_headers_seconds':time.monotonic()-request_started},indent=2))
                    if not 200<=response.status_code<300:
                        remote_state='http_error_response'
                        try:(out/'response.raw').write_bytes(response.content)
                        finally:response.close()
                        raise ValueError('本地模型HTTP失败：'+str(response.status_code))
                    try:raw=receive_json(response,out,request_started+cfg['request_deadline_seconds'])
                    finally:response.close()
                    (out/'http.json').write_text(json.dumps({'status':response.status_code,'url':local_url(cfg['base_url'])+'/chat/completions','protocol':'openai-json-v1','body_complete':True,'response_sha256':hashlib.sha256((out/'response.raw').read_bytes()).hexdigest(),'bytes':(out/'response.raw').stat().st_size,'elapsed_seconds':time.monotonic()-request_started},indent=2))
                    if not 200<=response.status_code<300:
                        remote_state='http_error_response';raise ValueError('本地模型HTTP失败：'+str(response.status_code))
                    remote_state='http_response_received'
                after_metrics=read_runtime_metrics(client,cfg['base_url'])
                observation=runtime_observation(payload['enable_thinking'],before_metrics,after_metrics,
                    request_started_unix,time.time(),cfg['model_name'],raw.get('usage',{}) if isinstance(raw,dict) else {})
                observation.update(requested_thinking_budget=payload['thinking_budget'],requested_max_tokens=payload['max_tokens'],
                    effective_thinking_budget=None,thinking_budget_verification='not_reported_by_metrics')
                (out/'runtime-observation.json').write_text(json.dumps(observation,ensure_ascii=False,indent=2))
            if isinstance(raw,dict) and raw.get('choices') and raw['choices'][0].get('finish_reason') in ('stop','length','content_filter'):
                remote_state='server_finished'
            if self.store.stop_event.is_set():
                status='interrupted';raise ValueError('服务关闭，原始响应已保留，须人工重试')
            choice=raw['choices'][0]
            if choice.get('finish_reason') in ('stop','length','content_filter'):remote_state='server_finished'
            if choice.get('finish_reason')!='stop':raise ValueError('模型输出未完整结束：'+str(choice.get('finish_reason')))
            text=choice['message']['content']
            if not isinstance(text,str):raise ValueError('模型content不是文本')
            (out/'response-content.txt').write_text(text)
            stripped=text.strip()
            if stripped.startswith('```json') and stripped.endswith('```'):stripped=stripped[7:-3].strip()
            proposal=json.loads(stripped);(out/'proposal.json').write_text(json.dumps(proposal,ensure_ascii=False,indent=2))
            if supplied.get('output_schema_id')=='local-video-extraction-v5':
                expanded,expansion_errors=expand_compact(proposal)
                (out/'proposal-expanded.json').write_text(json.dumps(expanded,ensure_ascii=False,indent=2))
                (out/'expansion.json').write_text(json.dumps({'derived_from_raw':True,'raw_proposal_sha256':hashlib.sha256((out/'proposal.json').read_bytes()).hexdigest(),'reference_errors':expansion_errors,'semantic_repair':False},ensure_ascii=False,indent=2))
            validation=self.validate(job,proposal,supplied,json.loads((out/'output-schema.json').read_text()))
            (out/'validation.json').write_text(json.dumps(validation,ensure_ascii=False,indent=2))
            if not validation['citation_check_pass']:
                status='rejected';raise ValueError('引用/角色校验失败：'+'；'.join(validation['errors']))
            status='completed_pending_review'
        except Exception as exc:
            from web.services.scan_model_gate import Blocked
            if isinstance(exc,Blocked):status='queued';remote_state='not_sent'
            error=type(exc).__name__+': '+str(exc)[:2000]
            if out.is_dir():
                try:(out/'failure.json').write_text(json.dumps({'status':status,'error':error,'remote_completion_state':remote_state,'automatic_replay':False},ensure_ascii=False,indent=2))
                except OSError:pass
        if out.is_dir():
            (out/'remote-completion.json').write_text(json.dumps({'state':remote_state,'server_finished':remote_state=='server_finished','automatic_replay':False},indent=2))
        with self.store.connect() as c:
            c.execute("UPDATE model_jobs SET status=?,error=?,remote_completion_state=? WHERE id=? AND artifact_dir=? AND status='running'",(status,error,remote_state,job['id'],str(out)))
            c.execute('UPDATE model_attempts SET status=?,error=? WHERE id=?',(status,error,attempt))
        return True
    def artifacts(self, ident):
        job=self.get(ident);result={'job':job,'qualified_GT_count':0,'semantic_reviewed':False,'audio_reviewed':False}
        if job['artifact_dir']:
            out=Path(job['artifact_dir'])
            for name in ('input-manifest','parameters','proposal','validation','http','runtime-observation','output-schema','transmission','proposal-expanded','expansion','http-body'):
                if (out/(name+'.json')).is_file():result[name]=json.loads((out/(name+'.json')).read_text())
        if 'runtime-observation' not in result:
            result['runtime-observation']={'requested_thinking':result.get('parameters',{}).get('enable_thinking'),
                'effective_thinking':None,'consistency':'unverified','reason':'本次记录没有可归属的服务状态凭据'}
        return result
    def start(self):
        with self.store.connect() as c:
            c.execute("UPDATE model_attempts SET status='interrupted',error='服务中断，原始输出保留' WHERE status='running'")
            c.execute("UPDATE model_jobs SET status='interrupted',remote_completion_state='unknown_remote_completion',remote_idle_confirmed=0,error='服务中断，服务端完成未知，请确认原服务空闲后重试' WHERE status='running'")
        def work():
            while not self.store.stop_event.is_set():
                try:
                    if self.tick():continue
                except Exception:
                    import logging
                    logging.getLogger(__name__).exception('模型视频提炼队列失败')
                self.store.stop_event.wait(1)
        self.thread=threading.Thread(target=work,daemon=True,name='video-model-serial-worker');self.thread.start()
