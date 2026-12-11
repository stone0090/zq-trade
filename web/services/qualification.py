"""Isolated append-only qualification inputs. No network, orders, or notifications."""
import json,sqlite3,uuid,hashlib,math,re
from pathlib import Path
from datetime import datetime,timezone

def encode(v):return json.dumps(v,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False)
def digest(v):return hashlib.sha256(encode(v).encode()).hexdigest()
def stamp(v):
 d=datetime.fromisoformat(v.replace('Z','+00:00'))
 if d.tzinfo is None:raise ValueError('时点须包含时区')
 return d.astimezone(timezone.utc)
def text(v):
 if not isinstance(v,str) or not v.strip():raise ValueError('来源、复核人与说明必须具体填写')
 return v
KEYS=('stock_id','result_id','task_id','request_id','input_sha256','image_sha256','decision_cutoff','evaluation_stage','mode','direction','branch','rule_version')
class Store:
 def __init__(self,path,source_db,artifact_root,clock=None):
  self.path=Path(path);self.source_db=Path(source_db).resolve();self.artifact_root=Path(artifact_root).resolve();self.clock=clock or (lambda:datetime.now(timezone.utc))
  if self.path.resolve()==self.source_db.resolve():raise ValueError('资格库必须独立')
 def connect(self):
  self.path.parent.mkdir(parents=True,exist_ok=True);c=sqlite3.connect(self.path);c.row_factory=sqlite3.Row
  c.executescript('''CREATE TABLE IF NOT EXISTS records(id TEXT PRIMARY KEY,kind TEXT NOT NULL,body TEXT NOT NULL,received_at TEXT NOT NULL);
  CREATE TRIGGER IF NOT EXISTS no_update BEFORE UPDATE ON records BEGIN SELECT RAISE(ABORT,'immutable'); END;
  CREATE TRIGGER IF NOT EXISTS no_delete BEFORE DELETE ON records BEGIN SELECT RAISE(ABORT,'immutable'); END;''');return c
 def append(self,kind,body):
  ident=uuid.uuid4().hex
  with self.connect() as c:c.execute('INSERT INTO records VALUES(?,?,?,?)',(ident,kind,encode(body),self.clock().isoformat()))
  return ident
 def get(self,ident,kind=None):
  with self.connect() as c:r=c.execute('SELECT * FROM records WHERE id=?',(ident,)).fetchone()
  if not r or (kind and r['kind']!=kind):raise ValueError('证据记录不存在或类型不符')
  return {**dict(r),'body':json.loads(r['body'])}
 def register(self,result_id):
  # Clients provide only result ID; server reads stock/task/input from the source ledger.
  with sqlite3.connect(self.source_db.as_uri()+'?mode=ro',uri=True) as c:
   c.row_factory=sqlite3.Row
   parent='COALESCE(r.parent_task_id,r.task_id)' if 'parent_task_id' in {x[1] for x in c.execute('PRAGMA table_info(scan_results)')} else 'r.task_id'
   r=c.execute('SELECT r.*,t.stock_id AS owner_stock,t.id AS parent_task FROM scan_results r JOIN analysis_tasks t ON t.id='+parent+' WHERE r.id=?',(result_id,)).fetchone()
  if not r or r['stock_id']!=r['owner_stock']:raise ValueError('任务与品种身份不符')
  result=json.loads(r['result_json']);joint=result['score_card']['joint_judgement'];directory=Path(joint['artifact_directory']).resolve()
  if not directory.is_relative_to(self.artifact_root):raise ValueError('冻结资料不在允许的独立目录')
  public=json.loads((directory/'input.json').read_text());image=(directory/'input.png').read_bytes()
  if digest({k:v for k,v in public.items() if k!='input_sha256'})!=public['input_sha256'] or hashlib.sha256(image).hexdigest()!=public['image_sha256']:raise ValueError('冻结输入或图像指纹不一致')
  if public['task_id']!=r['parent_task'] or any(joint['input_binding'].get(k)!=public.get(k) for k in KEYS if k not in ('stock_id','result_id')):raise ValueError('原结果绑定不一致')
  stamp(public['decision_cutoff'])
  binding={k:public[k] for k in KEYS if k not in ('stock_id','result_id')};binding.update(stock_id=r['stock_id'],result_id=result_id)
  return self.append('result',{'binding':binding,'public':public,'source_result_sha256':digest(result),'original_decision':joint['decision'],'source_result':result,'instrument':{'symbol':r['symbol'] if 'symbol' in r.keys() else public.get('symbol','未提供品种名称'),'market':public.get('market')}})
 def revoke(self,ident,reason):
  record=self.get(ident)
  if record['kind'] not in ('policy','review'):raise ValueError('仅可撤销政策或复核')
  text(reason)
  return self.append('revocation',{'target':ident,'reason':reason})
 def revoked(self,ident):
  with self.connect() as c:return any(json.loads(r[0]).get('target')==ident for r in c.execute("SELECT body FROM records WHERE kind='revocation'"))
 def list_records(self,kind):
  with self.connect() as c:rows=c.execute('SELECT * FROM records WHERE kind=? ORDER BY received_at DESC',(kind,)).fetchall()
  return [{**dict(r),'body':json.loads(r['body']),'revoked':self.revoked(r['id'])} for r in rows]
 def policy(self,d):
  for k in ('version','owner','source','note'):text(d.get(k))
  if d.get('authority')!='personal_policy':raise ValueError('此入口仅接受个人策略，不认证老师规则')
  start,end=stamp(d['valid_from']),stamp(d['expires_at'])
  if start>=end or end<=self.clock():raise ValueError('策略有效期无效或已过期')
  if not d.get('markets') or any(x not in ('us','hk','cn','fx','futures') for x in d['markets']):raise ValueError('须明确市场范围')
  if not d.get('candidate_policy',{}).get('note') or d['candidate_policy'].get('purpose')!='watch_only':raise ValueError('须明确候选池仅供关注的个人政策')
  risk=d.get('risk_policy',{})
  for k in ('budget','quantity_step','multiplier'):
   if isinstance(risk.get(k),bool) or not isinstance(risk.get(k),(int,float)) or not math.isfinite(risk[k]) or risk[k]<=0:raise ValueError('须明确风险预算、数量单位和乘数')
  for k in ('currency','quantity_unit','cost_requirement','source'):text(risk.get(k))
  fundamental=d.get('fundamental_policy',{})
  if not fundamental.get('required_facts') or not all(isinstance(x,str) and x.strip() for x in fundamental['required_facts']):raise ValueError('基本面须列出个人待查事实')
  if not fundamental.get('note'):raise ValueError('须声明这是个人基本面流程，非老师通用硬条件')
  if not d.get('directions') or any(x not in ('long','short') for x in d['directions']):raise ValueError('须明确交易方向范围')
  if d.get('mode')!='standard' or d.get('branch')!='ordinary':raise ValueError('本批仅接普通标准分支，经验分支需独立来源核验')
  return self.append('policy',d)
 def review(self,d):
  result=self.get(d['result_ref'],'result');binding=result['body']['binding']
  if d.get('binding')!=binding:raise ValueError('复核须精确绑定同品种、任务、输入、图像、截止及分支')
  policy=self.get(d['policy_ref'],'policy')
  if self.revoked(d['policy_ref']) or self.clock()>=stamp(policy['body']['expires_at']):raise ValueError('政策已撤销或过期')
  for k in ('reviewer','source','note'):text(d.get(k))
  asof=stamp(d['facts_as_of']);cutoff=stamp(binding['decision_cutoff']);end=stamp(d['expires_at'])
  if asof>cutoff or asof>self.clock() or end<=self.clock():raise ValueError('事实超出截止或复核已过期')
  risk=d.get('risk',{})
  for k in ('entry','initial_stop','quantity','multiplier','fx','cost_total'):
   if isinstance(risk.get(k),bool) or not isinstance(risk.get(k),(float,int)) or not math.isfinite(risk[k]) or risk[k]<0 or (k!='cost_total' and risk[k]==0):raise ValueError('风险值无效，不能默认费用或汇率')
  if risk['entry']==risk['initial_stop']:raise ValueError('原止损必须有正距离')
  if (binding['direction']=='long')!=(risk['initial_stop']<risk['entry']):raise ValueError('原止损方向不符')
  for k in ('source','cost_source','fx_source','price_currency','budget_currency'):text(risk.get(k))
  fundamental=d.get('fundamentals',{})
  if fundamental.get('conclusion') not in ('approved','rejected','unknown'):raise ValueError('基本面结论无效')
  for k in ('source','note','snapshot_sha256'):text(fundamental.get(k))
  if not re.fullmatch(r'[0-9a-f]{64}',fundamental['snapshot_sha256']):raise ValueError('基本面快照须提供SHA256指纹')
  required=self.get(d['policy_ref'])['body']['fundamental_policy']['required_facts']
  if set(fundamental.get('facts',{}))!=set(required) or any(not isinstance(v,str) or not v.strip() for v in fundamental['facts'].values()):raise ValueError('须逐项填写个人要求的事实依据')
  if fundamental['conclusion']=='approved' and any(v.strip().lower() in ('unknown','未知','待查','不详') for v in fundamental['facts'].values()):raise ValueError('未知事实不能替代基本面通过')
  ids={x['bar_id'] for x in result['body']['public']['bars']};dimensions=d.get('model_review',{})
  if set(dimensions)!=set(('DL','PT','LK','SF','TY','DN')):raise ValueError('须逐维核查，通用勾选不能代替')
  for item in dimensions.values():
   if item.get('state') not in ('reviewed','unknown','rejected'):raise ValueError('逐维复核结论无效')
   text(item.get('note'))
   if not item.get('bar_ids') or any(x not in ids for x in item['bar_ids']):raise ValueError('复核引用须在本次冻结K线范围内')
  return self.append('review',d)
 def resolve(self,result_ref,review_ref,now=None,capability=None):
  now=stamp(now) if now else self.clock();r=self.get(result_ref,'result');review=self.get(review_ref,'review');d=review['body'];binding=r['body']['binding'];p=self.get(d['policy_ref'],'policy');policy=p['body']
  checks={k:'unknown' for k in ('policy','candidate_policy','risk','fundamentals','model_evidence_review')};issues=[]
  if d['result_ref']!=result_ref or d['binding']!=binding:raise ValueError('复核不属于本结果')
  cutoff=stamp(binding['decision_cutoff'])
  if self.revoked(review_ref) or self.revoked(d['policy_ref']):issues.append('政策或复核已撤销')
  if stamp(review['received_at'])>now or stamp(p['received_at'])>cutoff or stamp(policy['valid_from'])>cutoff or now>=stamp(policy['expires_at']) or now>=stamp(d['expires_at']):issues.append('策略迟于原截止/未生效/过期，或复核尚未收到')
  if r['body']['public'].get('market') not in policy['markets'] or binding['mode']!=policy['mode'] or binding['branch']!=policy['branch'] or binding['direction'] not in policy['directions']:issues.append('市场、模式或分支不适用')
  if issues:return {'checks':checks,'issues':issues,'binding':binding,'notification_eligible':False}
  checks['candidate_policy']='met';risk=d['risk'];rp=policy['risk_policy'];total=abs(risk['entry']-risk['initial_stop'])*risk['quantity']*risk['multiplier']*risk['fx']+risk['cost_total']
  checks['risk']='met' if total<=rp['budget'] and risk['budget_currency']==rp['currency'] and risk['multiplier']==rp['multiplier'] and abs(risk['quantity']/rp['quantity_step']-round(risk['quantity']/rp['quantity_step']))<1e-9 else 'not_met'
  checks['fundamentals']={'approved':'met','rejected':'not_met','unknown':'unknown'}[d['fundamentals']['conclusion']]
  checks['model_evidence_review']='not_met' if any(x['state']=='rejected' for x in d['model_review'].values()) else ('met' if all(x['state']=='reviewed' for x in d['model_review'].values()) else 'unknown')
  # Personal policy is complete, but cannot self-certify global model/rule capability.
  cap=capability or {'state':'unknown','missing':['独立GT语料及老师/原声/截止认证','未参与校准的盲测分组','模型权重/提示词/协议/schema绑定','逐维误差和假阳性验收标准及实测报告','独立审阅与启用批准']}
  if cap.get('state')!='verified':issues.append('全局模型/规则能力尚未独立GT验证，个人政策不能替代')
  # No accepting arbitrary capability flag: only a dedicated future verifier may certify it.
  else:issues.append('本批未实现能力证书验证器，不接受通用verified自声明')
  return {'checks':checks,'personal_policy_complete':True,'capability':cap,'risk_total':total,'binding':binding,'review_received_at':review['received_at'],'evaluation_at':now.isoformat(),'historical_entry_authorized':False,'post_cutoff_review':stamp(review['received_at'])>cutoff,'issues':issues,'notification_eligible':False,'teacher_rule_verified':False,'evidence_scope':'人工声明与冻结K线引用校验；费用、汇率、基本面来源未外部实证，快照仅校验指纹格式'}
 def evaluate(self,result_ref,review_ref,answer,base_checks,now=None):
  from web.services.scan_joint_m29.contract import evaluate
  proof=self.resolve(result_ref,review_ref,now);checks={**base_checks,**proof['checks']};public=self.get(result_ref,'result')['body']['public'];out=evaluate(public,answer,adapter_checks=checks)
  ident=self.append('evaluation',{'result_ref':result_ref,'review_ref':review_ref,'proof':proof,'joint':out,'source_result_modified':False})
  return {'evaluation_id':ident,'proof':proof,'joint':out}

 def evaluate_saved(self,result_ref,review_ref):
  result=self.get(result_ref,'result')['body'];public=result['public'];original=result['source_result']
  from web.services.source_receipts import verify
  receipt=(original.get('score_card',{}).get('market_data_provenance') or {}).get('source_receipt')
  checks,source_proof=verify(receipt,public)
  answer=original.get('score_card',{}).get('model_review')
  if not isinstance(answer,dict):raise ValueError('原冻结结果缺少模型结构化输出，不能用客户端回答替代')
  out=self.evaluate(result_ref,review_ref,answer,checks)
  out['source_proof']=source_proof
  return out
