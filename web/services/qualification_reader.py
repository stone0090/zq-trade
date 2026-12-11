"""Read exact append-only evidence; never certify global capability or mutate ledgers."""
import hashlib,json,os,sqlite3
from datetime import datetime,timezone
from pathlib import Path
from web import config
from web.services.qualification import Store,KEYS,digest
GATES=('policy','model_evidence_review','candidate_policy','risk','fundamentals')
class ReadOnlyStore(Store):
    def connect(self):
        conn=sqlite3.connect(self.path.resolve().as_uri()+'?mode=ro',uri=True)
        conn.row_factory=sqlite3.Row
        return conn

def resolve_public(public, *, result_id=None, now=None):
    now=now or datetime.now(timezone.utc)
    out={'checks':{k:'unknown' for k in GATES},'issues':[],
         'notification_eligible':False,'capability_verified':False,
         'historical_entry_authorized':False,'source_result_modified':False,
         'evaluated_at':now.isoformat(),'binding':{k:public.get(k) for k in KEYS if k not in ('stock_id','result_id')}}
    def fail(reason):
        # A partial resolve must never escape as certified evidence after an
        # artifact/schema/ledger error. The exact verification did not finish.
        out['checks']={k:'unknown' for k in GATES}
        out['missing']=list(GATES)
        out['issues'].append(reason)
        return out
    if os.environ.get('ZQ_QUALIFICATION_ENABLED','0')!='1':return fail('资格记录读取未启用')
    path=Path(os.environ.get('ZQ_QUALIFICATION_DB',str(Path(config.DB_PATH).parent/'qualification.db')))
    if not path.is_file():return fail('尚无保存的个人政策或精确输入复核记录')
    try:
        store=ReadOnlyStore(path,config.DB_PATH,os.environ.get('ZQ_QUALIFICATION_ARTIFACT_ROOT',str(config.CHARTS_DIR)))
        # Do not create a database, migrate a schema, register or append on read.
        with store.connect() as conn:
            matches=[]
            for row in conn.execute("SELECT * FROM records WHERE kind='result' ORDER BY received_at DESC,rowid DESC"):
                body=json.loads(row['body']);binding=body['binding']
                if result_id is not None and binding.get('result_id')!=result_id:continue
                if any(binding.get(k)!=public.get(k) for k in KEYS if k not in ('stock_id','result_id')):continue
                matches.append((row['id'],body))
            candidates=[]
            for ref,body in matches:
                for review in conn.execute("SELECT rowid AS ledger_order,* FROM records WHERE kind='review' ORDER BY received_at DESC,rowid DESC"):
                    content=json.loads(review['body'])
                    if content.get('result_ref')==ref:candidates.append((review['received_at'],review['ledger_order'],review['id'],ref,body,content))
        if not candidates:return fail('没有与本次任务、请求、输入、图像、截止及分支完全匹配的复核')
        _,_,review_ref,result_ref,registered,review=max(candidates,key=lambda x:(x[0],x[1]))
        binding=registered['binding'];out.update(result_ref=result_ref,review_ref=review_ref,policy_ref=review.get('policy_ref'))
        with sqlite3.connect(Path(config.DB_PATH).resolve().as_uri()+'?mode=ro',uri=True) as conn:
            conn.row_factory=sqlite3.Row
            row=conn.execute('SELECT * FROM scan_results WHERE id=?',(binding['result_id'],)).fetchone()
            stock=conn.execute('SELECT * FROM stocks WHERE id=?',(binding['stock_id'],)).fetchone()
            latest=conn.execute('SELECT id FROM scan_results WHERE stock_id=? ORDER BY created_at DESC,rowid DESC LIMIT 1',(binding['stock_id'],)).fetchone()
        if not row or row['stock_id']!=binding['stock_id']:return fail('复核来源结果或品种身份不符')
        if not stock or stock['end_date'] is not None or stock['monitoring_state']!='enabled' or stock['analysis_task_id']!=binding['task_id'] or not latest or latest[0]!=row['id']:return fail('已有新输入或品种停用；旧复核仅供历史查看')
        original=json.loads(row['result_json'])
        if digest(original)!=registered['source_result_sha256']:return fail('来源结果原件指纹不一致')
        directory=Path(original['score_card']['joint_judgement']['artifact_directory']).resolve()
        if not directory.is_relative_to(store.artifact_root):return fail('来源原件不在允许目录')
        saved=json.loads((directory/'input.json').read_text())
        if saved!=public or digest({k:v for k,v in saved.items() if k!='input_sha256'})!=public['input_sha256'] or hashlib.sha256((directory/'input.png').read_bytes()).hexdigest()!=public['image_sha256']:return fail('冻结输入或图像原件与本次复核不符')
        if review.get('binding')!=binding:return fail('复核的任务、输入、图像、截止、阶段或分支不匹配')
        proof=store.resolve(result_ref,review_ref,now=now.isoformat())
        out.update(proof)
        answer=original.get('score_card',{}).get('model_review')
        from .scan_joint_m29.contract import schema_errors
        schema=json.loads((Path(__file__).parent/'scan_joint_m29/model_output.schema.json').read_text())
        model_present=isinstance(answer,dict) and not schema_errors(answer,schema) and all(answer.get(k)==public.get(k) for k in KEYS if k not in ('stock_id','result_id'))
        out.update(manual_review_read=True,model_output_present=model_present)
        if not model_present:
            out['checks']['model_evidence_review']='unknown'
            out['issues'].append('原结果没有合法且精确绑定的模型输出；人工审阅声明不能替代模型原件')
        # Only a future dedicated certificate verifier may resolve this field.
        out['checks']['policy']='unknown'
        out.update(result_ref=result_ref,review_ref=review_ref,policy_ref=review['policy_ref'],source_result_modified=False)
        out.update(policy_version=store.get(review['policy_ref'],'policy')['body'].get('version'),
                   review_source=review.get('source'),review_note=review.get('note'))
        out['missing']=[k for k,v in out['checks'].items() if v=='unknown']
        return out
    except (ValueError,KeyError,TypeError,OSError,sqlite3.Error) as exc:
        return fail('资格记录无法核验：'+str(exc))

def for_result(result_id):
    with sqlite3.connect(Path(config.DB_PATH).resolve().as_uri()+'?mode=ro',uri=True) as conn:
        row=conn.execute('SELECT result_json FROM scan_results WHERE id=?',(result_id,)).fetchone()
    if not row:raise ValueError('扫描结果不存在')
    result=json.loads(row[0]);joint=(result.get('score_card') or {}).get('joint_judgement') or {}
    if not joint.get('artifact_directory'):raise ValueError('普通规则结果不使用独立模型资格复核接口')
    directory=Path(joint['artifact_directory']).resolve()
    root=Path(os.environ.get('ZQ_QUALIFICATION_ARTIFACT_ROOT',str(config.CHARTS_DIR))).resolve()
    if not directory.is_relative_to(root):raise ValueError('冻结原件不在允许目录')
    public=json.loads((directory/'input.json').read_text())
    proof=resolve_public(public,result_id=result_id)
    original_checks=result['score_card']['joint_judgement'].get('adapter_checks',{})
    checks={**original_checks,**proof['checks']}
    required={'source','cutoff','closed_bars','policy','model_evidence_review'}
    required.update({'candidate_policy'} if public.get('evaluation_stage')=='daily_pool' else {'risk','fundamentals'})
    labels={'source':'行情来源','cutoff':'截止时间','closed_bars':'完整K线','policy':'独立能力证书','model_evidence_review':'逐维模型证据复核','candidate_policy':'个人关注政策','risk':'风险资料','fundamentals':'基本面资料'}
    reasons={'policy':'尚无经过独立GT盲测验收并可验证的能力证书；个人声明不能替代',
             'model_evidence_review':'需要精确绑定当前冻结结果的逐维复核',
             'candidate_policy':'需要在原截止前生效且未撤销、未过期的关注政策'}
    if proof.get('model_output_present') is False:
        reasons['model_evidence_review']='原结果缺少合法且精确绑定的模型输出；人工审阅声明不能替代模型原件'
    return {'result_id':result_id,'binding':public.get('input_sha256'),'proof':proof,
            'gates':[{'key':k,'label':label if k in required else label+'（其他阶段资料）','required':k in required,'state':checks.get(k,'unknown'),'reason':reasons.get(k,'按本次来源原件或个人复核资料核验') if checks.get(k,'unknown')=='unknown' else '已读取对应证据；不代表当前实时行情、全局能力或交易资格'} for k,label in labels.items()],
            'original_decision':result['score_card']['joint_judgement']['decision'],
            'notification_eligible':False,'source_result_modified':False}
