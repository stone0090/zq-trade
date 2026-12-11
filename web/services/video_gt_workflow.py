"""Explicit external evidence review and offline M66/M67 exports. Never infers."""
import json,uuid,os,copy,zipfile
from pathlib import Path
from datetime import datetime,timezone
from filelock import FileLock
from web.services.video_case_review import Store as Base,tool,nonempty

FIELDS={'sample_class','teacher_verdict','teacher_reason','qualification_review','reviews','structure_start','structure_end','structure_group','episode_group','structure_representative_case_id','decision_frame','decision_frame_seconds','video_decision_cutoff_seconds','market_cutoff','market_data','bar_time_contract','private_teacher_evidence','source_receipt','symbol','timeframe','mode','split'}
class Store(Base):
 def connect(self):
  c=super().connect();os.chmod(self.root,0o700)
  c.executescript('''CREATE TABLE IF NOT EXISTS gt_ledgers(id TEXT PRIMARY KEY,body TEXT NOT NULL);
  CREATE TABLE IF NOT EXISTS gt_exports(id TEXT PRIMARY KEY,body TEXT NOT NULL);
  CREATE TRIGGER IF NOT EXISTS gt_ledgers_no_update BEFORE UPDATE ON gt_ledgers BEGIN SELECT RAISE(ABORT,'immutable'); END;
  CREATE TRIGGER IF NOT EXISTS gt_ledgers_no_delete BEFORE DELETE ON gt_ledgers BEGIN SELECT RAISE(ABORT,'immutable'); END;
  CREATE TRIGGER IF NOT EXISTS gt_exports_no_update BEFORE UPDATE ON gt_exports BEGIN SELECT RAISE(ABORT,'immutable'); END;
  CREATE TRIGGER IF NOT EXISTS gt_exports_no_delete BEFORE DELETE ON gt_exports BEGIN SELECT RAISE(ABORT,'immutable'); END;''');return c
 def verify(self,meta):
  q=tool('qualification');q.check_ref(meta['candidates']);source=tool('review_cases').load(Path(meta['candidates']['path']))
  for ref in (source.get('original_web_artifacts') or {}).values():q.check_ref(ref)
  return source
 def register_source(self,ref,label):
  path=tool('qualification').check_ref(ref);source=tool('review_cases').load(path)
  if source.get('schema')!='private-video-gt-candidate-pointers-v1':raise ValueError('只接受明确候选来源，不能把老师答案账本当来源')
  tool('qualification').source_refs(source)
  import hashlib
  ident=hashlib.sha256(('native:'+ref['sha256']).encode()).hexdigest()[:32]
  self.root.mkdir(parents=True,exist_ok=True)
  with FileLock(str(self.root/'register.lock')):
   with self.connect() as c:
    if c.execute('SELECT id FROM packets WHERE id=?',(ident,)).fetchone():return self.detail(ident)
   directory=self.root/ident;directory.mkdir();os.chmod(directory,0o700)
   saved=directory/'candidates.json';saved.write_bytes(path.read_bytes());os.chmod(saved,0o600)
   meta={'id':ident,'label':nonempty(label),'candidates':{'path':str(saved),'sha256':ref['sha256']},'external_source':ref}
   with self.connect() as c:c.execute('INSERT INTO packets VALUES(?,?)',(ident,json.dumps(meta,ensure_ascii=False)))
   self.append(ident,tool('review_cases').stage(saved))
  return self.detail(ident)
 def append(self,ident,packet):
  revision=super().append(ident,packet)
  with self.connect() as c:path=c.execute('SELECT path FROM revisions WHERE id=?',(revision,)).fetchone()[0]
  os.chmod(path,0o600);return revision
 def detail(self,ident,assets=True):
  meta,packet,revision=self.snapshot(ident);source=self.verify(meta);audit=tool('review_cases').structure_audit(packet['cases']);cards=[]
  for case in packet['cases']:
   item={'case':case,'source_status':'pending','source_problems':[],'asr':[],'frames':[]}
   if case.get('source_receipt'):
    try:
     ref=case['source_receipt'];tool('qualification').check_ref(ref);receipt=tool('review_cases').load(Path(ref['path']))
     if assets:item.update(asr=receipt['selected_asr_segments'],frames=[{'frame_id':f['frame_id'],'seconds':f['actual_seconds'],'url':f'/api/video-case-review/packets/{ident}/cases/{case["case_id"]}/frames/{n}'} for n,f in enumerate(receipt['frames'])])
     tool('source_receipts').validate(ref,Path(meta['candidates']['path']),case);item['source_status']='declaration_verified'
    except (ValueError,KeyError,OSError,TypeError) as e:item['source_problems'].append(str(e))
   elif source.get('video_binding_verified') is True and source.get('transcript_video_binding_verified') is True:
    item['source_status']='binding_declared_not_teacher_certified'
    bundle=tool('review_cases').load(tool('qualification').check_ref({'path':source['source_bundle'],'sha256':source['source_bundle_sha256']}))
    if assets:item['frames']=[{'frame_id':str(n),'seconds':f['time_seconds'],'url':f'/api/video-case-review/packets/{ident}/cases/{case["case_id"]}/frames/{n}'} for n,f in enumerate(bundle.get('frames',[]))]
   else:item['source_problems'].append('缺独立来源回执；旧声明不能自动补齐听审')
   item['required_evidence_fields']=sorted(FIELDS);item['case_binding_sha256']=tool('qualification').binding(case);cards.append(item)
  return {'id':ident,'label':meta['label'],'revision_id':revision,'candidates':cards,'audit':audit,'source_kind':source.get('source_kind_declared') or (packet['cases'][0].get('source_kind') if packet['cases'] else 'unknown'),'pending_candidates':len(cards),'qualified_GT_count':0,'count_basis':'工程资格与来源声明不等于真实老师听审；工程夹具不计200–500','semantic_certification_performed':False,'candidate_source':meta['candidates']}
 def frame(self,ident,case_id,index):
  meta,packet,_=self.snapshot(ident);matches=[c for c in packet['cases'] if c['case_id']==case_id]
  if len(matches)!=1:raise ValueError('候选不存在')
  if matches[0].get('source_receipt'):return super().frame(ident,case_id,index)
  source=self.verify(meta);q=tool('qualification');bundle=tool('review_cases').load(q.check_ref({'path':source['source_bundle'],'sha256':source['source_bundle_sha256']}));frames=bundle.get('frames',[])
  if index<0 or index>=len(frames):raise ValueError('画面不存在')
  f=frames[index];path=q.check_ref({'path':f['path'],'sha256':f['sha256']})
  if path.suffix.lower()!='.png':raise ValueError('仅显示PNG证据')
  return path
 def evidence(self,ident,data):
  if set(data)-{'case_id','revision_id','reviewer','note','fields','explicit_external_review'}:raise ValueError('无效证据提交字段')
  nonempty(data.get('reviewer'));nonempty(data.get('note'))
  if data.get('explicit_external_review') is not True:raise ValueError('必须明确外部人工审阅，系统不生成听审声明')
  fields=data.get('fields')
  if not isinstance(fields,dict) or set(fields)-FIELDS:raise ValueError('不能改写原模型答案、原始来源或入库凭据')
  json.dumps(fields,allow_nan=False)
  # Missing evidence can be staged; every supplied frozen ref must exist unchanged.
  tool('qualification').check_nested_refs(fields)
  with FileLock(str(self.root/'review.lock')):
   _,packet,revision=self.snapshot(ident)
   if data.get('revision_id')!=revision:raise ValueError('待核包已更新，请刷新')
   matches=[c for c in packet['cases'] if c['case_id']==data.get('case_id')]
   if len(matches)!=1:raise ValueError('候选身份不符')
   matches[0].update(copy.deepcopy(fields));matches[0]['qualified_gt']=False
   if matches[0].get('source_receipt'):
    try:
     receipt=tool('source_receipts').validate(matches[0]['source_receipt'],Path(self.get(ident)['candidates']['path']),matches[0])
     source=self.verify(self.get(ident));original=next(c for c in source['candidates'] if c['candidate_id']==matches[0]['candidate_id'])
     for key,value in [('video_interval_seconds',receipt['derived_video_interval_seconds']),('raw_utterance',receipt['derived_selected_asr_text'])]:
      if original.get(key) is None:matches[0][key]=value
    except (ValueError,KeyError,OSError,TypeError):pass # Pending receipts stay pending; never synthesize verification.
   matches[0]['web_evidence_review']={'reviewer':data['reviewer'],'note':data['note'],'reviewed_at':datetime.now(timezone.utc).isoformat(),'semantic_certification_performed':False}
   self.append(ident,packet)
  return self.detail(ident)
 def ledger(self):
  with self.connect() as c:r=c.execute('SELECT body FROM gt_ledgers ORDER BY rowid DESC LIMIT 1').fetchone()
  if not r:return None
  meta=json.loads(r[0]);tool('qualification').check_ref(meta['ledger']);return meta
 def audit_ledger(self):
  meta=self.ledger()
  if not meta:return {'ledger':None,'actual_teacher_GT':0,'engineering_fixture_rows':0,'declared_teacher_evidence_representatives':0,'model_calls':0}
  audit=tool('review_cases').structure_audit(tool('review_cases').load(Path(meta['ledger']['path'])))
  return {'ledger':meta,'audit':audit,'actual_teacher_GT':0,'engineering_fixture_rows':audit['engineering_fixture_rows'],'declared_teacher_evidence_representatives':audit['declared_teacher_evidence_representatives'],'model_calls':0}
 def admit(self,ident,data,check_only=False):
  nonempty(data.get('reviewer'));nonempty(data.get('note'))
  if data.get('explicit_independent_review') is not True:raise ValueError('必须明确独立审核；检查不能自动认证老师')
  with FileLock(str(self.root/'admit.lock')):
   _,packet,revision=self.snapshot(ident)
   if revision!=data.get('revision_id'):raise ValueError('待核包已更新，请刷新')
   selected=data.get('case_ids')
   if not isinstance(selected,list) or not selected or len(set(selected))!=len(selected):raise ValueError('请明确选择案例')
   if not set(selected)<=set(c['case_id'] for c in packet['cases']):raise ValueError('未知案例')
   for case in packet['cases']:case['qualified_gt']=case['case_id'] in selected
   private=self.root/'private';private.mkdir(parents=True,exist_ok=True);os.chmod(private,0o700)
   ident_out=uuid.uuid4().hex;review_path=private/('review-'+ident_out+'.json');tool('review_cases').save(review_path,packet);os.chmod(review_path,0o600)
   previous=self.ledger();combined,audit=tool('review_cases').admit(review_path,Path(previous['ledger']['path']) if previous else None)
   out={'admission_allowed':audit['admission_allowed'],'audit':audit,'actual_teacher_GT':0,'model_calls':0,'qualified_GT_written':0}
   if not audit['admission_allowed'] or check_only:return out
   path=private/('ledger-'+ident_out+'.json');tool('review_cases').save(path,combined);os.chmod(path,0o600)
   meta={'id':ident_out,'packet_id':ident,'revision_id':revision,'ledger':{'path':str(path),'sha256':tool('audit_cases').fingerprint(path)},'reviewer':data['reviewer'],'note':data['note'],'created_at':datetime.now(timezone.utc).isoformat()}
   with self.connect() as c:c.execute('INSERT INTO gt_ledgers VALUES(?,?)',(ident_out,json.dumps(meta,ensure_ascii=False)))
   return {**out,'ledger':meta,'reviewed_declaration_rows_written':len(selected)}
 def export(self,rules_ref):
  if not rules_ref:raise ValueError('必须显式指定M67规则包path与SHA；旧M66无规则导出拒绝')
  with FileLock(str(self.root/'admit.lock')):
   meta=self.ledger()
   if not meta:raise ValueError('尚无经过资格链审核的账本')
   ident=uuid.uuid4().hex;public=self.root/'public'/ident;private=self.root/'private'/'exports'/ident
   result=tool('export_blind').export(Path(meta['ledger']['path']),public,private,rules_ref=rules_ref)
   manifest={'path':str(public/'inputs.json'),'sha256':tool('audit_cases').fingerprint(public/'inputs.json')}
   info={'id':ident,'public_manifest':manifest,'rules_ref':rules_ref,'private_answers':{'path':str(private/'answers.json'),'sha256':tool('audit_cases').fingerprint(private/'answers.json')},'binding':json.loads((public/'inputs.json').read_text())['frozen_rules']['binding'],'ledger_ref':meta['ledger'],'result':result,'model_calls':0,'actual_teacher_GT':0,'created_at':datetime.now(timezone.utc).isoformat()}
   with self.connect() as c:c.execute('INSERT INTO gt_exports VALUES(?,?)',(ident,json.dumps(info,ensure_ascii=False)))
   return info
 def exports(self):
  with self.connect() as c:return [json.loads(r[0]) for r in c.execute('SELECT body FROM gt_exports ORDER BY rowid DESC')]
 def export_info(self,ident):
  with self.connect() as c:r=c.execute('SELECT body FROM gt_exports WHERE id=?',(ident,)).fetchone()
  if not r:raise ValueError('导出记录不存在')
  return json.loads(r[0])
 def public_zip(self,ident):
  info=self.export_info(ident);q=tool('qualification');manifest_path=q.check_ref(info['public_manifest']);manifest=json.loads(manifest_path.read_text());root=manifest_path.parent
  if manifest.get('schema')!='public-video-blind-input-v3':raise ValueError('拒绝无规则绑定的旧公开输入')
  cases=tool('review_cases').load(q.check_ref(info['ledger_ref']))
  if not all(r['declared_review_complete'] for r in tool('review_cases').structure_audit(cases)['rows']):raise ValueError('资格来源已变更；拒绝新的公开下载')
  frozen=tool('frozen_rules').validate(info['rules_ref'],cases)
  if frozen['binding_sha256']!=manifest['frozen_rules']['binding_sha256']:raise ValueError('规则绑定不符')
  files=[manifest_path]
  for ref in [manifest['frozen_rules']['rules'],manifest['frozen_rules']['protocol'],*(c['image'] for c in manifest['cases'])]:
   path=(root/ref['path']).resolve()
   if path.parent!=root or Path(ref['path']).name!=ref['path']:raise ValueError('公开文件引用越界')
   files.append(q.check_ref({'path':str(path),'sha256':ref['sha256']}))
  archive=self.root/'public'/('download-'+ident+'.zip')
  with zipfile.ZipFile(archive,'w',zipfile.ZIP_DEFLATED) as z:
   for path in files:z.writestr(path.name,path.read_bytes())
  return archive
 def private_answers(self,ident):return tool('qualification').check_ref(self.export_info(ident)['private_answers'])
 def rounds(self,ident):
  info=self.export_info(ident);root=self.root/'private'/'rounds';root.mkdir(parents=True,exist_ok=True);os.chmod(root,0o700)
  return tool('build_blind_rounds').build(info['public_manifest'],info['rules_ref'],root/uuid.uuid4().hex)
 def context(self,ident,case_id,start_line=None,end_line=None):
  meta,packet,_=self.snapshot(ident);source=self.verify(meta)
  if source.get('original_web_artifacts'):return super().context(ident,case_id,start_line,end_line)
  case=next((c for c in packet['cases'] if c['case_id']==case_id),None)
  if not case:raise ValueError('候选不存在')
  q=tool('qualification');bundle=tool('review_cases').load(q.check_ref({'path':source['source_bundle'],'sha256':source['source_bundle_sha256']}));transcript=bundle['transcript'];rows=[json.loads(line) for line in q.check_ref(transcript).read_text().splitlines()]
  segments=[{k:v for k,v in line.items() if k!='source_line'} for line in transcript['segments']]
  if segments!=rows:raise ValueError('冻结转写与原行不一致')
  total=len(rows);start=1 if start_line is None else start_line;end=total if end_line is None else end_line
  if type(start) is not int or type(end) is not int or not 1<=start<=end<=total:raise ValueError('连续范围越界')
  return {'case_id':case_id,'start_line':start,'end_line':end,'total_lines':total,'lines':[{'source_line':n,**rows[n-1]} for n in range(start,end+1)],'source_integrity_verified':True,'audio_or_semantics_verified':False}
