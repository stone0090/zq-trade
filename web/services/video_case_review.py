"""Web bridge to the existing offline video-evidence tools. No inference or GT writes."""
import importlib,sys,json,os,uuid,sqlite3,time,copy
from pathlib import Path
from filelock import FileLock
TOOLS=Path('/Users/stone/Code/local-llm-benchmark/scripts/video_evidence')
def tool(name):
 if str(TOOLS) not in sys.path:sys.path.insert(0,str(TOOLS))
 module=importlib.import_module(name)
 if Path(module.__file__).resolve()!=TOOLS/(name+'.py'):raise ValueError('离线工具模块路径冲突')
 return module
def nonempty(value):
 if not isinstance(value,str) or not value.strip():raise ValueError('请填写审阅人和具体说明')
 return value.strip()
class Store:
 def __init__(self,root):self.root=Path(root).resolve()
 def connect(self):
  self.root.mkdir(parents=True,exist_ok=True);c=sqlite3.connect(self.root/'index.db');c.row_factory=sqlite3.Row
  c.executescript('''CREATE TABLE IF NOT EXISTS packets(id TEXT PRIMARY KEY,body TEXT NOT NULL);
  CREATE TABLE IF NOT EXISTS revisions(id TEXT PRIMARY KEY,packet_id TEXT NOT NULL,path TEXT NOT NULL,sha256 TEXT NOT NULL);
  CREATE TRIGGER IF NOT EXISTS revisions_no_update BEFORE UPDATE ON revisions BEGIN SELECT RAISE(ABORT,'immutable'); END;
  CREATE TRIGGER IF NOT EXISTS revisions_no_delete BEFORE DELETE ON revisions BEGIN SELECT RAISE(ABORT,'immutable'); END;
  CREATE TRIGGER IF NOT EXISTS packets_no_update BEFORE UPDATE ON packets BEGIN SELECT RAISE(ABORT,'immutable'); END;
  CREATE TRIGGER IF NOT EXISTS packets_no_delete BEFORE DELETE ON packets BEGIN SELECT RAISE(ABORT,'immutable'); END;''');return c
 def list(self):
  with self.connect() as c:ids=[r[0] for r in c.execute('SELECT id FROM packets ORDER BY rowid DESC')]
  return [self.detail(i,assets=False) for i in ids]
 def get(self,ident):
  with self.connect() as c:r=c.execute('SELECT body FROM packets WHERE id=?',(ident,)).fetchone()
  if not r:raise ValueError('待核包不存在')
  return json.loads(r[0])
 def verify(self,meta):
  receipts=tool('source_receipts');receipts.check_ref(meta['candidates']);source=tool('review_cases').load(Path(meta['candidates']['path']))
  for ref in source['original_web_artifacts'].values():receipts.check_ref(ref)
  return source
 def snapshot(self,ident):
  meta=self.get(ident);self.verify(meta)
  with self.connect() as c:r=c.execute('SELECT * FROM revisions WHERE packet_id=? ORDER BY rowid DESC LIMIT 1',(ident,)).fetchone()
  ref={'path':r['path'],'sha256':r['sha256']};tool('source_receipts').check_ref(ref)
  return meta,tool('review_cases').load(Path(ref['path'])),r['id']
 def append(self,ident,packet):
  revision=uuid.uuid4().hex;path=self.root/ident/('review-'+revision+'.json');tool('review_cases').save(path,packet)
  with self.connect() as c:c.execute('INSERT INTO revisions VALUES(?,?,?,?)',(revision,ident,str(path),tool('audit_cases').fingerprint(path)))
  return revision
 def register(self,artifacts,label):
  adapter=tool('adapt_web_candidates');review=tool('review_cases');audit=tool('audit_cases');source=adapter.adapt(Path(artifacts).resolve())
  import hashlib
  ident=hashlib.sha256(json.dumps(source['original_web_artifacts'],sort_keys=True).encode()).hexdigest()[:32]
  self.root.mkdir(parents=True,exist_ok=True)
  with FileLock(str(self.root/'register.lock')):
   with self.connect() as c:existing=c.execute('SELECT id FROM packets WHERE id=?',(ident,)).fetchone()
   if existing:return self.detail(ident)
   directory=self.root/ident;directory.mkdir(exist_ok=True);path=directory/'candidates.json';review.save(path,source);packet=review.stage(path)
   for case in packet['cases']:
    try:
     receipt=tool('source_receipts').prepare(path,case['candidate_id']);receipt_path=directory/('source-'+case['candidate_id']+'.json');review.save(receipt_path,receipt)
     case['source_receipt']={'path':str(receipt_path),'sha256':audit.fingerprint(receipt_path)}
    except (ValueError,KeyError,OSError) as error:case['source_preparation_error']=str(error)
   meta={'id':ident,'label':label,'candidates':{'path':str(path),'sha256':audit.fingerprint(path)},'tools':{n:audit.fingerprint(TOOLS/(n+'.py')) for n in ('adapt_web_candidates','review_cases','source_receipts','audit_cases')}}
   with self.connect() as c:c.execute('INSERT INTO packets VALUES(?,?)',(ident,json.dumps(meta,ensure_ascii=False)))
   self.append(ident,packet)
  return self.detail(ident)
 def detail(self,ident,assets=True):
  meta,packet,revision=self.snapshot(ident);source=self.verify(meta);cases=packet['cases'];audit=tool('review_cases').structure_audit(cases)
  cards=[]
  for case in cases:
   receipt=None
   if case.get('source_receipt'):
    tool('source_receipts').check_ref(case['source_receipt']);receipt=tool('review_cases').load(Path(case['source_receipt']['path']))
   card={'case':case,'source_status':'pending','source_problems':[],'asr':[],'frames':[]}
   if receipt:
    try:tool('source_receipts').validate(case['source_receipt'],Path(meta['candidates']['path']),case);card['source_status']='declaration_verified'
    except (ValueError,KeyError,OSError) as error:card['source_problems'].append(str(error))
    if assets:card.update(asr=receipt['selected_asr_segments'],frames=[{'frame_id':f['frame_id'],'seconds':f['actual_seconds'],'url':f'/api/video-case-review/packets/{ident}/cases/{case["case_id"]}/frames/{n}'} for n,f in enumerate(receipt['frames'])])
   else:card['source_problems'].append(case.get('source_preparation_error','缺独立来源回执'))
   cards.append(card)
  # Global source failure cannot be hidden by per-row declaration audit.
  complete_sources=all(c['source_status']=='declaration_verified' for c in cards)
  return {'id':ident,'label':meta['label'],'revision_id':revision,'candidates':cards,'audit':audit,'source_kind':source['source_kind_declared'] if source['source_kind_declared'] in ('weekly_video','daily_video','course_video') else 'unknown','pending_candidates':len(cases),'qualified_GT_count':audit['countable_claim_rows'] if complete_sources else 0,'count_basis':'每个跨视频结构组至多一名完整合格代表，不按截图数计数','semantic_certification_performed':False}
 def review(self,ident,data):
  allowed={'case_id','revision_id','reviewer','note','review_status','structure_group','representative','split'}
  if set(data)-allowed:raise ValueError('人工初审不能改原模型答案或声明GT合格')
  nonempty(data.get('reviewer'));nonempty(data.get('note'))
  if data.get('review_status') not in ('pending','needs_evidence','rejected'):raise ValueError('初审不能代替正式来源及老师裁决认证')
  if data.get('split') not in ('','teaching','calibration','holdout'):raise ValueError('分组用途无效')
  group=data.get('structure_group')
  if not isinstance(group,str) or not isinstance(data.get('representative'),bool):raise ValueError('结构分组资料无效')
  self.root.mkdir(parents=True,exist_ok=True)
  with FileLock(str(self.root/'review.lock')):
   meta,packet,revision=self.snapshot(ident)
   if data.get('revision_id')!=revision:raise ValueError('待核包已更新，请刷新后审阅')
   matches=[c for c in packet['cases'] if c['case_id']==data.get('case_id')]
   if len(matches)!=1:raise ValueError('候选身份不符')
   case=matches[0];case.update(review_status=data['review_status'],web_review={'reviewer':data['reviewer'],'note':data['note'],'reviewed_at':__import__('datetime').datetime.now(__import__('datetime').timezone.utc).isoformat()},structure_group=group.strip() or None,episode_group=group.strip() or None,structure_representative_case_id=case['case_id'] if data['representative'] else None,split=data['split'] or None)
   self.append(ident,packet)
  return self.detail(ident)
 def admission_check(self,ident):
  meta,packet,revision=self.snapshot(ident);trial=copy.deepcopy(packet)
  for case in trial['cases']:case['qualified_gt']=True
  path=self.root/ident/('admission-check-'+uuid.uuid4().hex+'.json');tool('review_cases').save(path,trial)
  try:
   combined,audit=tool('review_cases').admit(path,None)
   return {'admission_allowed':audit['admission_allowed'],'audit':audit,'qualified_GT_written':0,'semantic_certification_performed':False}
  except (ValueError,KeyError,OSError) as error:return {'admission_allowed':False,'reason':str(error),'qualified_GT_written':0,'semantic_certification_performed':False}
 def frame(self,ident,case_id,index):
  meta,packet,_=self.snapshot(ident);cases=[c for c in packet['cases'] if c['case_id']==case_id]
  if len(cases)!=1:raise ValueError('候选不存在')
  ref=cases[0].get('source_receipt');tool('source_receipts').check_ref(ref);receipt=tool('review_cases').load(Path(ref['path']))
  if index<0 or index>=len(receipt['frames']):raise ValueError('画面不存在')
  frame=receipt['frames'][index];tool('source_receipts').check_ref(frame)
  return Path(frame['path'])
 def context(self,ident,case_id,start_line=None,end_line=None):
  """Read continuous actual ASR; frozen bundle/manifest must match each original row."""
  import hashlib,math
  meta,packet,_=self.snapshot(ident);source=self.verify(meta)
  cases=[c for c in packet['cases'] if c['case_id']==case_id]
  if len(cases)!=1:raise ValueError('候选身份不符')
  refs=source['original_web_artifacts']
  def read_json(ref):
   raw=Path(ref['path']).read_bytes()
   if hashlib.sha256(raw).hexdigest()!=ref['sha256']:raise ValueError('冻结资料指纹不符')
   return json.loads(raw)
  bundle=read_json(refs['input-bundle.json']);manifest=read_json(refs['input-manifest.json']);transcript=bundle['transcript'];path=Path(transcript['path'])
  if not path.is_absolute():raise ValueError('转写路径必须来自冻结的绝对引用')
  raw=path.read_bytes()
  if hashlib.sha256(raw).hexdigest()!=transcript['sha256']:raise ValueError('真实转写文件与冻结SHA不一致')
  actual=[json.loads(line) for line in raw.decode('utf-8').splitlines()]
  segments=manifest['segments']
  if segments!=transcript['segments'] or len(segments)!=len(actual):raise ValueError('冻结完整转写范围或manifest不一致')
  lines=[]
  for index,(record,segment) in enumerate(zip(actual,segments),1):
   if segment.get('source_line')!=index or {k:v for k,v in segment.items() if k!='source_line'}!=record:raise ValueError('冻结ASR与真实转写行号、时间或原文不一致')
   if not isinstance(record.get('text'),str) or any(type(record.get(k)) not in (int,float) or not math.isfinite(record[k]) for k in ('start','end')) or record['start']<0 or record['end']<record['start']:raise ValueError('原转写行内容或时间无效')
   lines.append({'source_line':index,**record})
  total=len(lines)
  if not total:raise ValueError('原转写为空')
  declared=cases[0].get('model_candidate_expanded',{}).get('reasoning_context') or {}
  suggestion=[declared.get('start_line'),declared.get('end_line')]
  if not (all(type(x) is int for x in suggestion) and 1<=suggestion[0]<=suggestion[1]<=total):
   selected=cases[0].get('source_lines') or [];suggestion=[min(selected),max(selected)] if selected else [1,total]
  start=suggestion[0] if start_line is None else start_line;end=suggestion[1] if end_line is None else end_line
  if type(start) is not int or type(end) is not int or not 1<=start<=end<=total:raise ValueError('连续范围须在原转写行号内，不能倒序或超出边界')
  return {'case_id':case_id,'start_line':start,'end_line':end,'total_lines':total,'lines':lines[start-1:end],'suggested_range':suggestion,'suggestion_authority':'model_declared_or_reference_span_only_not_independent_evidence','source_sha256':transcript['sha256'],'source_integrity_verified':True,'audio_or_semantics_verified':False,'scope':'冻结bundle和manifest与真实ASR文件逐行一致；保留原始转写，未独立听审，不是完整视频全文认证'}
