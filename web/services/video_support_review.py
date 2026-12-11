"""Append-only source-bound video review; no model calls, repairs or GT admission."""
import base64,hashlib,json,os,uuid,math,subprocess
from datetime import datetime,timezone
from pathlib import Path
from filelock import FileLock

def digest(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    return h.hexdigest()
def canonical(value):return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
def cited_frames(value):
    result=set()
    if isinstance(value,dict):
        for key,item in value.items():
            if key=='frame_ids':
                if not isinstance(item,list) or any(type(x) is not int for x in item):raise ValueError('图片引用须为整数列表')
                result.update(item)
            else:result.update(cited_frames(item))
    elif isinstance(value,list):
        for item in value:result.update(cited_frames(item))
    return result
def review_frames(view,proposal):
    result=cited_frames(view);actions={x['id']:x for x in proposal.get('actions',[]) if isinstance(x,dict) and 'id' in x};seen=set()
    def action_frames(ident):
        if ident in seen:return
        seen.add(ident)
        if ident not in actions:return
        item=actions[ident];result.update(cited_frames(item))
        for earlier in item.get('after',[]):action_frames(earlier)
    for ident in view.get('action_refs',[]):action_frames(ident)
    return result
class SupportReview:
    def __init__(self,store):
        self.store=store
        self.root=store.db.parent/'video-support-reviews'
    def source(self,ident):
        job=self.store.model_queue.get(ident)
        if job['status'] in ('queued','running','paused') or not job.get('artifact_dir'):raise ValueError('只复核已结束并落盘的模型答案')
        out=Path(job['artifact_dir']).resolve()
        if not out.is_relative_to((self.store.db.parent/'video-model-artifacts').resolve()):raise ValueError('原答不在本任务资料范围')
        answer=out/'response-content.txt';manifest=out/'input-manifest.json';bundle=Path(job['bundle_path'])
        if digest(bundle)!=job['bundle_sha256']:raise ValueError('源文bundle指纹改变，不能沿用复核')
        proposal=json.loads(answer.read_text());supplied=json.loads(manifest.read_text())
        assembled=out/'response-assembled.json'
        if assembled.is_file() and json.loads(assembled.read_text())['choices'][0]['message']['content']!=answer.read_text():raise ValueError('原答正文与实际响应附件不一致')
        evidence=json.loads(bundle.read_text())
        if digest(out/'input-bundle.json')!=job['bundle_sha256'] or supplied.get('bundle_sha256')!=job['bundle_sha256'] or supplied['segments']!=evidence['transcript']['segments']:raise ValueError('manifest源文与冻结job/bundle不一致')
        request=json.loads((out/'request.json').read_text());parameters=json.loads((out/'parameters.json').read_text())
        if digest(out/'request.json')!=parameters.get('request_sha256'):raise ValueError('原冻结request指纹不符')
        content=request['messages'][1]['content'];request_source=json.loads(content[0]['text'])
        request_source=request_source.get('source_input',request_source)
        if 'segment_rows' in request_source:
            if request_source['interval_seconds']!=supplied.get('interval_seconds') or any(supplied.get(k)!=v for k,v in request_source.get('source_metadata',{}).items()):raise ValueError('manifest来源元数据与冻结request不一致')
            segments=[dict(zip(request_source['segment_columns'],row)) for row in request_source['segment_rows']]
            for i,row in enumerate(segments):
                for key in request_source.get('absent_segment_fields',{}).get(str(i),[]):row.pop(key,None)
            frame_rows=request_source['frame_rows']
            request_frames=[dict(zip(request_source['frame_columns'],row)) for row in frame_rows]
        else:
            if request_source!=supplied:raise ValueError('manifest与实际冻结request附件不一致')
            segments=request_source['segments'];request_frames=request_source['provided_frames']
        if segments!=supplied['segments']:raise ValueError('manifest源文与实际冻结request不一致')
        if not isinstance(proposal,dict) or not isinstance(proposal.get('valuable_views'),list):raise ValueError('原答没有合法观点列表，保留失败')
        frames=supplied['provided_frames']
        if len(content)-1!=len(frames) or len(request_frames)!=len(frames):raise ValueError('冻结request图片池数量不一致')
        bundle_frames=evidence.get('frames',[])
        for f in frames:
            if not Path(f['path']).is_file() or digest(Path(f['path']))!=f['sha256']:raise ValueError('实际图片指纹改变，不能沿用复核')
            if not any(Path(x['path']).resolve()==Path(f['path']).resolve() and x['sha256']==f['sha256'] and x['time_seconds']==f['actual_seconds'] for x in bundle_frames):raise ValueError('manifest图片与原bundle来源不一致')
        for f,declared,image in zip(frames,request_frames,content[1:]):
            if any(declared.get(k)!=f[k] for k in ('frame_id','actual_seconds','sha256')):raise ValueError('manifest图池与实际冻结request不一致')
            try:pixel=base64.b64decode(image['image_url']['url'].split(',',1)[1],validate=True)
            except (KeyError,ValueError):raise ValueError('冻结request图片编码无效')
            if hashlib.sha256(pixel).hexdigest()!=f['sha256']:raise ValueError('冻结request图片字节与实际来源不一致')
        views={}
        for i,v in enumerate(proposal['valuable_views']):
            key=v.get('id') or 'view-index-'+str(i)
            if key in views:raise ValueError('观点身份重复')
            views[key]=v
            if any(fid not in {f['frame_id'] for f in frames} for fid in review_frames(v,proposal)):raise ValueError('原观点、条件或关联动作引用了未提供画面，保留失败')
        validation=json.loads((out/'validation.json').read_text()) if (out/'validation.json').is_file() else {}
        fingerprint={'answer_sha256':digest(answer),'manifest_sha256':digest(manifest),'bundle_sha256':digest(bundle),'request_sha256':digest(out/'request.json'),'frame_sha256':{str(f['frame_id']):f['sha256'] for f in frames}}
        return job,proposal,supplied,views,validation,fingerprint
    def history(self,ident):
        # ident comes from an existing DB job, not a file path submitted by the client.
        path=self.root/ident/'reviews.jsonl'
        if not path.exists():return []
        previous=None;rows=[]
        for line in path.read_text().splitlines():
            row=json.loads(line);payload={k:v for k,v in row.items() if k!='record_sha256'}
            if row['previous_record_sha256']!=previous or canonical(payload)!=row['record_sha256']:raise ValueError('追加审阅链指纹不一致')
            previous=row['record_sha256'];rows.append(row)
        return rows
    def detail(self,ident):
        job,proposal,manifest,views,validation,fingerprint=self.source(ident)
        rows=self.history(ident);current={}
        for r in rows:
            if r['source_fingerprint']==fingerprint:current[r['review']['view_id']]=r
        blockers=[]
        if job['status']!='completed_pending_review' or validation.get('citation_check_pass') is not True:blockers.append('原答严格校验未通过；追加审阅不能修复原答')
        frames={x['frame_id']:x for x in manifest['provided_frames']};items=[]
        for vid,v in views.items():
            record=current.get(vid);review=record['review'] if record else None
            if not review or review['semantic_status']!='reviewed' or review['unresolved_issues']:blockers.append(vid+'：语义未决或需要修正')
            if not review or any(x['support']!='supports' or x['method']!='actual_pixels_viewed' for x in review['frame_reviews']):blockers.append(vid+'：图片支持未知、不支持或未实际看图')
            if not review or review['actual_dependencies_status']!='reviewed':blockers.append(vid+'：实际证据依赖未决')
            if any(a not in {x.get('id') for x in proposal.get('actions',[])} for a in v.get('action_refs',[])):blockers.append(vid+'：原动作引用未解析')
            items.append({'view_id':vid,'claim':v.get('claim'),'original_view':v,'frames':[frames[x] for x in sorted(review_frames(v,proposal))],'latest_review':review,'record_id':record['id'] if record else None})
        if any(r['source_fingerprint']!=fingerprint for r in rows):blockers.append('历史审阅绑定旧答案/来源，不能沿用')
        if not views:blockers.append('没有可审观点')
        return {'job_id':ident,'original_job_status':job['status'],'source_fingerprint':fingerprint,'items':items,
                'actual_dependencies_original':proposal.get('cross_partition_dependencies',[]),'segments':manifest['segments'],
                'contexts_original':proposal.get('contexts',[]),'actions_original':proposal.get('actions',[]),'term_notes_original':proposal.get('term_notes',[]),
                'history':rows,'knowledge_admission':{'allowed':False,'eligible_for_separate_review':not blockers,'blockers':blockers,'storage_implemented':False},
                'reviewer_identity_authenticated':False,'blindness_authenticated':False,'policy':'knowledge_review','qualified_GT':0,'model_calls':0}
    def append(self,ident,data):
        job,proposal,manifest,views,validation,fingerprint=self.source(ident)
        if data.get('source_fingerprint')!=fingerprint:raise ValueError('提交的答案/源文/图片指纹已过期')
        vid=data.get('view_id')
        if not isinstance(vid,str) or vid not in views:raise ValueError('观点不存在')
        if data.get('semantic_status') not in ('pending','needs_correction','reviewed'):raise ValueError('语义状态无效')
        if data.get('actual_dependencies_status') not in ('pending','needs_correction','reviewed'):raise ValueError('实际依赖复核状态无效')
        for key in ('reviewer','semantic_notes'):
            if not isinstance(data.get(key),str) or not data[key].strip():raise ValueError('请填写审阅人及具体语义说明')
        if not isinstance(data.get('unresolved_issues'),list) or any(not isinstance(x,str) or not x.strip() for x in data['unresolved_issues']):raise ValueError('未决问题须为非空文字列表')
        frames={x['frame_id']:x for x in manifest['provided_frames']};records=data.get('frame_reviews',[]);expected=review_frames(views[vid],proposal)
        if not isinstance(records,list) or any(not isinstance(x,dict) or type(x.get('frame_id')) is not int for x in records) or len(records)!=len(expected) or {x.get('frame_id') for x in records}!=expected:raise ValueError('须逐项复核观点引用的每张图片')
        for row in records:
            f=frames.get(row['frame_id'])
            if not f or row.get('actual_seconds')!=f['actual_seconds'] or row.get('frame_sha256')!=f['sha256']:raise ValueError('图片来源或实际时间不符')
            if row.get('support') not in ('supports','does_not_support','unknown') or row.get('method') not in ('actual_pixels_viewed','nearest_time_mapping','not_viewed'):raise ValueError('图片支持状态或查看方法无效')
            if row['support']=='supports' and row['method']!='actual_pixels_viewed':raise ValueError('最近时间映射或未看图不能认证支持')
            if not all(isinstance(row.get(k),str) and row[k].strip() for k in ('summary','rationale')):raise ValueError('须写实际图面摘要和支持/不支持理由')
            if set(row)-{'frame_id','actual_seconds','frame_sha256','support','method','summary','rationale'}:raise ValueError('图文审阅不接受自认证或替换来源字段')
        if not isinstance(data.get('actual_dependencies_notes'),str) or (data['actual_dependencies_status']=='reviewed' and not data['actual_dependencies_notes'].strip()):raise ValueError('实际依赖复核须保留具体说明')
        topics=data.get('topic_followups',[])
        if not isinstance(topics,list) or any(not isinstance(x,str) or not x.strip() for x in topics):raise ValueError('主题跟进须为文字列表，不作为证据来源')
        # Unknown extra fields cannot smuggle replacement claims/sources or reviewer certification.
        allowed={'source_fingerprint','view_id','reviewer','semantic_status','semantic_notes','unresolved_issues','actual_dependencies_status','actual_dependencies_notes','frame_reviews','topic_followups'}
        if set(data)-allowed:raise ValueError('只保存审阅附件，不能覆盖原答或认证GT')
        self.root.mkdir(parents=True,exist_ok=True);directory=self.root/ident;directory.mkdir(exist_ok=True)
        with FileLock(str(directory/'append.lock')):
            history=self.history(ident)
            # Recheck files immediately before append; never repair a changed answer.
            if self.source(ident)[-1]!=fingerprint:raise ValueError('保存前来源改变')
            row={'id':uuid.uuid4().hex,'created_utc':datetime.now(timezone.utc).isoformat(),'source_fingerprint':fingerprint,'review':data,
                 'reviewer_identity_authenticated':False,'blindness_authenticated':False,'topic_evidence_credit':False,'semantic_repair':False,
                 'qualified_GT':0,'previous_record_sha256':history[-1]['record_sha256'] if history else None}
            row['review_source']={'kind':'web_append_local_review','record_id':row['id'],'reviewer_reported':data['reviewer'],'identity_authenticated':False,'ledger_path':str(directory/'reviews.jsonl')}
            row['record_sha256']=canonical(row)
            with (directory/'reviews.jsonl').open('a') as f:f.write(json.dumps(row,ensure_ascii=False)+'\n');f.flush();os.fsync(f.fileno())
        return {'record':row,'state':self.detail(ident)}
    def frame(self,ident,fid):
        _,_,manifest,_,_,_=self.source(ident)
        frames=[f for f in manifest['provided_frames'] if f['frame_id']==fid]
        if len(frames)!=1:raise KeyError(fid)
        return Path(frames[0]['path'])

    def audio(self,ident,source_line):
        """Only frozen ASR segments of registered sealed course sources; no certification."""
        job,_,manifest,_,_,fingerprint=self.source(ident)
        row=self.store.get(job['video_id'])
        if row.get('source_kind')!='course_video' or row.get('stage') not in ('indexed','analyzed'):
            raise ValueError('原音仅支持已封存并登记的本地课程；采集中或其他来源不可用')
        bundle=json.loads(Path(job['bundle_path']).read_text());provenance=bundle.get('video_provenance',{})
        path=Path(row.get('path') or '').resolve()
        if not row.get('path') or not path.is_file() or path.suffix.lower() in ('.partial','.part','.tmp'):
            raise ValueError('登记媒体不存在或未封装')
        if str(path)!=str(Path(provenance.get('video_path','')).resolve()) or not row.get('sha256') or provenance.get('video_sha256')!=row['sha256']:
            raise ValueError('登记原音与冻结bundle来源不一致')
        if not bundle.get('video_binding_verified') or not bundle.get('transcript_video_binding_verified') or digest(path)!=row['sha256']:
            raise ValueError('原音实际SHA或转写绑定不匹配')
        segments=[x for x in manifest['segments'] if x.get('source_line')==source_line]
        if len(segments)!=1:raise ValueError('ASR行不存在或不唯一')
        segment=segments[0];start,end=segment['start'],segment['end'];interval=bundle.get('interval_seconds',[])
        if not all(type(x) in (int,float) and math.isfinite(x) for x in (start,end,row.get('duration'))) or not 0<=start<end<=row['duration'] or end-start>180 or len(interval)!=2 or not interval[0]<=start<end<=interval[1]:
            raise ValueError('原音区间越界或超过180秒')
        identity={'coverage_validation_version':'pts-contiguous-v2','source_fingerprint':fingerprint,'video_sha256':row['sha256'],'source_line':source_line,'range_seconds':[start,end],'time_basis':'registered_media_time_only','original_timeline_mapping':'unknown','audio_reviewed':False,'semantic_verified':False,'qualified_GT':0}
        directory=self.root/ident/'audio';directory.mkdir(parents=True,exist_ok=True);key=canonical(identity);target=directory/(key+'.wav');meta=directory/(key+'.json')
        with FileLock(str(directory/(key+'.lock'))):
            if target.exists() or meta.exists():
                if not target.is_file() or not meta.is_file():raise ValueError('原音缓存不完整')
                saved=json.loads(meta.read_text())
                if saved.get('binding')!=identity or saved.get('audio_sha256')!=digest(target) or saved.get('decoded',{}).get('coverage_validation_version')!='pts-contiguous-v2':raise ValueError('原音缓存绑定、SHA或连续性验收版本不符')
                return target,saved
            from web.services.video_research import media_python
            temporary=directory/(key+'.partial')
            code="""
import av,wave,sys,json
path,out,start,end=sys.argv[1],sys.argv[2],float(sys.argv[3]),float(sys.argv[4])
c=av.open(path)
if not c.streams.audio:raise ValueError('no audio track')
stream=c.streams.audio[0]
if c.duration is None or end>c.duration/av.time_base+0.01:raise ValueError('container duration invalid')
c.seek(max(0,int((start-1)*av.time_base)),backward=True)
r=av.AudioResampler(format='s16',layout='mono',rate=16000);written=0;cursor=round(start*16000);range_end=round(end*16000);pieces=0
with wave.open(out,'wb') as w:
 w.setnchannels(1);w.setsampwidth(2);w.setframerate(16000)
 for frame in c.decode(stream):
  if frame.pts is None:raise ValueError('missing audio timestamps')
  if float(frame.pts*frame.time_base)>end+1:break
  for f in r.resample(frame):
   if f.pts is None:raise ValueError('missing resampled timestamps')
   t=float(f.pts*f.time_base);lo=max(0,round((start-t)*16000));hi=min(f.samples,round((end-t)*16000))
   if hi>lo:
    actual_start=round(t*16000)+lo;actual_end=round(t*16000)+hi
    if abs(actual_start-cursor)>1:raise ValueError('audio PTS gap/overlap/reversal in requested interval')
    raw=f.to_ndarray().tobytes();w.writeframes(raw[lo*2:hi*2]);written+=hi-lo;cursor=actual_end;pieces+=1
c.close()
if abs(cursor-range_end)>1 or abs(written-(range_end-round(start*16000)))>1 or not pieces:raise ValueError('incomplete PTS endpoint coverage')
print(json.dumps({'decoded_samples':written,'sample_rate':16000,'channels':1,'duration_seconds':written/16000,'coverage_validation_version':'pts-contiguous-v2','start_sample':round(start*16000),'end_sample':cursor,'contiguous_pieces':pieces,'max_allowed_timestamp_rounding_samples':1}))
"""
            try:
                try:result=subprocess.run([media_python(),'-c',code,str(path),str(temporary),str(start),str(end)],capture_output=True,text=True,timeout=60)
                except subprocess.TimeoutExpired as exc:raise ValueError('原音局部解码超时，未保存可用音频') from exc
                if result.returncode:raise ValueError('原音解码失败：'+result.stderr[-400:])
                if digest(path)!=row['sha256'] or self.source(ident)[-1]!=fingerprint:raise ValueError('提取时来源改变')
                decoded=json.loads(result.stdout);saved={'binding':identity,'audio_sha256':digest(temporary),'decoded':decoded}
                temporary.replace(target);meta.write_text(json.dumps(saved,ensure_ascii=False,indent=2))
            finally:
                temporary.unlink(missing_ok=True)
        return target,saved
