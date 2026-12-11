"""Persistent local video evidence jobs; independent of GT and trading queues."""
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import signal
import sqlite3
import subprocess
import sys
import threading
import uuid
from contextlib import contextmanager
from urllib.parse import urlparse
import requests
from web import config

KINDS = ('course_video', 'weekly_video', 'daily_video')
DEFAULT_ROOT = Path('/Users/stone/Documents/Work/交易体系研究/原始资料/视频')
MEDIA_PYTHON = Path('/Users/stone/Documents/Work/交易体系研究/工具/视频分析环境/bin/python')
def media_python():
    return os.environ.get('ZQ_VIDEO_PYTHON') or (str(MEDIA_PYTHON) if MEDIA_PYTHON.is_file() else sys.executable)

class VideoStore:
    def __init__(self, db=None, root=None):
        self.db = Path(db or Path(config.DB_PATH).parent / 'video_research.db')
        self.default_root = str(Path(root or os.environ.get('ZQ_VIDEO_DIR', DEFAULT_ROOT)).resolve())
        self.stop_event = threading.Event()
        self.thread = None
        self.process = None
        self.db.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as c:
            c.executescript('''CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS videos (
            id TEXT PRIMARY KEY, source_url TEXT UNIQUE, local_source TEXT, source_kind TEXT NOT NULL,
            stage TEXT NOT NULL, error TEXT, sha256 TEXT, path TEXT, duration REAL,
            root TEXT NOT NULL, analysis_dir TEXT, start REAL, end REAL, created TEXT DEFAULT CURRENT_TIMESTAMP,
            updated TEXT DEFAULT CURRENT_TIMESTAMP, model_status TEXT DEFAULT 'disabled', qualified_gt INTEGER DEFAULT 0);
            CREATE TABLE IF NOT EXISTS model_jobs (id TEXT PRIMARY KEY, video_id TEXT NOT NULL, bundle_sha256 TEXT NOT NULL,
            bundle_path TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'paused', missing_evidence TEXT NOT NULL, created TEXT DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(video_id,bundle_sha256));
            CREATE TABLE IF NOT EXISTS full_runs(id TEXT PRIMARY KEY,video_id TEXT NOT NULL,video_sha256 TEXT NOT NULL,
            duration REAL NOT NULL,chunk_seconds REAL NOT NULL,overlap_seconds REAL NOT NULL,created TEXT DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(video_id,video_sha256,chunk_seconds,overlap_seconds));
            CREATE TABLE IF NOT EXISTS video_chunks(id TEXT PRIMARY KEY,run_id TEXT NOT NULL,ordinal INTEGER NOT NULL,
            start REAL NOT NULL,end REAL NOT NULL,stage TEXT NOT NULL DEFAULT 'pending',attempts INTEGER DEFAULT 0,
            analysis_dir TEXT,error TEXT,UNIQUE(run_id,ordinal));
            CREATE TABLE IF NOT EXISTS chunk_attempts(id TEXT PRIMARY KEY,chunk_id TEXT NOT NULL,analysis_dir TEXT NOT NULL,
            stage TEXT NOT NULL,error TEXT,created TEXT DEFAULT CURRENT_TIMESTAMP);''')
            c.execute('INSERT OR IGNORE INTO settings VALUES (?,?)', ('root', self.default_root))
        with self.connect() as c:
            c.execute('CREATE TABLE IF NOT EXISTS input_revisions(id TEXT PRIMARY KEY,chunk_id TEXT NOT NULL,parent_bundle_sha256 TEXT NOT NULL,bundle_sha256 TEXT NOT NULL,analysis_dir TEXT NOT NULL,manifest_path TEXT NOT NULL,manifest_sha256 TEXT NOT NULL,created TEXT DEFAULT CURRENT_TIMESTAMP)')
        with self.connect() as c:
            columns={r['name'] for r in c.execute('PRAGMA table_info(video_chunks)')}
            for name in ('executed_start','executed_end'):
                if name not in columns:c.execute('ALTER TABLE video_chunks ADD COLUMN '+name+' REAL')
        with self.connect() as c:
            c.execute('CREATE TABLE IF NOT EXISTS chartplayers_sources(video_id TEXT PRIMARY KEY REFERENCES videos(id),source_id TEXT NOT NULL UNIQUE,receipt_json TEXT NOT NULL)')
        from web.services.video_model import ModelQueue
        self.model_queue=ModelQueue(self)
    @contextmanager
    def connect(self):
        c = sqlite3.connect(self.db, timeout=15)
        c.row_factory = sqlite3.Row
        try:
            c.execute('PRAGMA journal_mode=WAL')
            yield c
            c.commit()
        except Exception:
            c.rollback()
            raise
        finally:
            c.close()
    def settings(self):
        with self.connect() as c:
            root = c.execute("SELECT value FROM settings WHERE key='root'").fetchone()[0]
        model=self.model_queue.settings()
        return {'root': root, 'model_enabled': model['can_execute'], 'model_status': 'frozen' if model['comparison_frozen'] else ('enabled' if model['execution_enabled'] else 'disabled'),
                'model_reason': '模型比较冻结中；候选不自动认证为GT' if model['comparison_frozen'] else '须人工提交执行；校验不等于GT认证', 'model_config':model,
                'asr_model': os.environ.get('ZQ_VIDEO_ASR_MODEL', '/Users/stone/Model/Whisper/faster-whisper-small')}
    def set_root(self, value):
        p = Path(value).expanduser()
        if not p.is_absolute():
            raise ValueError('视频目录须为绝对路径')
        p.mkdir(parents=True, exist_ok=True)
        with self.connect() as c:
            c.execute("UPDATE settings SET value=? WHERE key='root'", (str(p.resolve()),))
        return self.settings()
    def list(self):
        with self.connect() as c:
            rows=[dict(r) for r in c.execute("SELECT * FROM videos ORDER BY CASE source_kind WHEN 'weekly_video' THEN 0 WHEN 'daily_video' THEN 1 ELSE 2 END,created DESC,rowid DESC LIMIT 500")]
            for row in rows:
                receipt=c.execute('SELECT receipt_json FROM chartplayers_sources WHERE video_id=?',(row['id'],)).fetchone()
                if receipt:row['chartplayers']=json.loads(receipt[0])
            return rows
    def get(self, ident):
        with self.connect() as c:
            r = c.execute('SELECT * FROM videos WHERE id=?', (ident,)).fetchone()
        if not r:
            raise KeyError(ident)
        value=dict(r)
        with self.connect() as c:
            receipt=c.execute('SELECT receipt_json FROM chartplayers_sources WHERE video_id=?',(ident,)).fetchone()
        if receipt:value['chartplayers']=json.loads(receipt[0])
        return value
    def update(self, ident, **fields):
        allowed = {'stage','error','sha256','path','duration','analysis_dir','start','end','model_status'}
        if not fields.keys() <= allowed:
            raise ValueError('invalid update')
        with self.connect() as c:
            c.execute('UPDATE videos SET '+','.join(k+'=?' for k in fields)+',updated=CURRENT_TIMESTAMP WHERE id=?', (*fields.values(), ident))
    def submit(self, sources, kind, local=False, source_date=None):
        if kind not in KINDS:
            raise ValueError('来源类型无效')
        if not sources or len(sources) > 50:
            raise ValueError('每次提交1至50条来源')
        if source_date is not None:
            from datetime import date as Date
            try:
                import re
                if not isinstance(source_date,str) or not re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}',source_date):raise ValueError()
                Date.fromisoformat(source_date)
            except (ValueError,TypeError):raise ValueError('来源日期须为YYYY-MM-DD')
            if len(sources)!=1:raise ValueError('明确来源日期时请单条提交')
        root = self.settings()['root']
        rows = []
        with self.connect() as c:
            for source in sources:
                source = source.strip()
                if not source:
                    continue
                if local:
                    p = Path(source).expanduser()
                    if not p.is_absolute() or not p.is_file():
                        raise ValueError('本地文件不存在或不是绝对路径')
                    source = str(p.resolve())
                    old = c.execute('SELECT * FROM videos WHERE local_source=? AND source_kind=?', (source,kind)).fetchone()
                else:
                    u = urlparse(source)
                    if u.scheme not in ('http','https') or not u.hostname or u.username or u.password:
                        raise ValueError('仅支持不含账号密码的HTTP/HTTPS地址')
                    from .chartplayers_bridge import identity
                    chartplayers=identity(source)
                    if chartplayers:source=chartplayers[1]
                    old = c.execute('SELECT * FROM videos WHERE source_url=?', (source,)).fetchone()
                if old:
                    if not local and chartplayers and not c.execute('SELECT 1 FROM chartplayers_sources WHERE video_id=?',(old['id'],)).fetchone():
                        c.execute('INSERT INTO chartplayers_sources VALUES(?,?,?)',(old['id'],chartplayers[0],json.dumps({'state':'awaiting_capture','capture_observed':False,'file_saved':False,'full_decode':False,'semantic_review':False,'qualified_gt':False})))
                    if old['source_kind'] != kind:
                        raise ValueError('该来源已有不同类型记录，请核对课程/周会/每日扫描分类')
                    rows.append(dict(old))
                    continue
                ident = uuid.uuid4().hex
                # Page adapters cannot prove access to media; keep an explicit blocked state.
                stage = 'queued_import' if local else 'queued_download'
                error = None
                if not local and chartplayers:
                    stage,error='awaiting_capture','请先在已授权Chrome扩展中正常播放；这里只排队，不启动批量下载'
                elif not local and Path(urlparse(source).path).suffix.lower() not in ('.mp4','.mov','.mkv','.webm','.m4v'):
                    stage, error = 'unsupported', '此页面尚无可用媒体适配器，请提供有权访问的直链或导入本地视频'
                c.execute('INSERT INTO videos(id,source_url,local_source,source_kind,stage,error,root) VALUES(?,?,?,?,?,?,?)',
                          (ident,None if local else source,source if local else None,kind,stage,error,root))
                if not local and chartplayers:
                    c.execute('INSERT INTO chartplayers_sources VALUES(?,?,?)',(ident,chartplayers[0],json.dumps({'state':'awaiting_capture','capture_observed':False,'file_saved':False,'full_decode':False,'semantic_review':False,'qualified_gt':False})))
                rows.append(dict(c.execute('SELECT * FROM videos WHERE id=?',(ident,)).fetchone()))
        # Commit user tasks before any companion write; remote failure cannot
        # roll back or lose a pasted source. Retries reuse the same source identity.
        for row in rows:
            if not local and self.get(row['id']).get('chartplayers'):
                self.register_chartplayers(row['id'],source_date)
        return [self.get(row['id']) for row in rows]

    def register_chartplayers(self,ident,date=None,force=False):
        from .chartplayers_bridge import register_source
        row=self.get(ident);previous=row.get('chartplayers')
        if previous is None:raise ValueError('不是ChartPlayers来源')
        if row['stage'] in ('queued_validation','validating','claimed'):raise ValueError('任务正在校验，稍后再登记')
        if previous.get('registration',{}).get('registered') and date is None and not force:return row
        if date is None:date=previous.get('registration_requested_date')
        result=register_source(row['source_url'],row['source_kind'],date)
        receipt={**previous,'registration':result,'registration_requested_date':date}
        if not previous.get('full_decode'):
            receipt['state']=result['state'];receipt['reason']=result['reason']
        with self.connect() as c:c.execute('UPDATE chartplayers_sources SET receipt_json=? WHERE video_id=?',(json.dumps(receipt,ensure_ascii=False),ident))
        if not previous.get('full_decode') and not row['analysis_dir']:
            self.update(ident,stage=result['state'],error=result['reason'])
        if result.get('registered') and not previous.get('full_decode') and not row['analysis_dir']:
            return self.sync_chartplayers(ident)
        return self.get(ident)

    def sync_chartplayers(self, ident):
        from .chartplayers_bridge import snapshot
        row=self.get(ident)
        with self.connect() as c:
            ref=c.execute('SELECT source_id,receipt_json FROM chartplayers_sources WHERE video_id=?',(ident,)).fetchone()
        if not ref:raise ValueError('不是ChartPlayers采集来源')
        previous=json.loads(ref['receipt_json'])
        if row['stage'] in ('queued_validation','validating'):raise ValueError('文件校验中，请等待完成')
        receipt=snapshot(ref['source_id'],row['source_url'],row['source_kind'])
        if previous.get('registration'):
            receipt['registration']=previous['registration']
            receipt['registration_requested_date']=previous.get('registration_requested_date')
        if previous.get('full_decode'):
            # Refresh capture information without erasing original accepted evidence.
            latest={k:receipt.get(k) for k in ('state','component_online','capture_observed','capture_count','download_status','reason')}
            receipt={**previous,'latest_capture_state':latest}
        with self.connect() as c:c.execute('UPDATE chartplayers_sources SET receipt_json=? WHERE video_id=?',(json.dumps(receipt,ensure_ascii=False),ident))
        if not previous.get('full_decode') and not row['analysis_dir']:
            self.update(ident,stage=receipt['state'],error=receipt['reason'])
        return self.get(ident)

    def queue_chartplayers_verify(self, ident):
        row=self.sync_chartplayers(ident)
        receipt=row['chartplayers']
        if not receipt.get('file_saved'):raise ValueError('未取得保存文件记录；元数据或捕获请求不能进行离线分析')
        if receipt.get('download_status')!='downloaded' or receipt.get('component_validation_version')!='full-decode-v2' or not receipt.get('component_full_decode_reported') or not receipt.get('component_complete_media_reported'):
            raise ValueError('旧首帧或未获资格的保存记录不得接入整期；先在下载组件完成full-decode-v2校验')
        if receipt.get('expected_player_duration_seconds') is not None and not receipt.get('component_source_duration_coverage_reported'):raise ValueError('组件未验证播放器时长覆盖')
        self.update(ident,stage='queued_validation',error=None)
        return self.get(ident)

    def verify_chartplayers(self,row):
        from . import chartplayers_bridge as bridge
        ident=row['id'];receipt=row['chartplayers'];directory=Path(row['root'])/ident
        directory.mkdir(parents=True,exist_ok=True);target=directory/('chartplayers-'+uuid.uuid4().hex+'.mp4')
        self.update(ident,stage='validating',error=None)
        try:
            source=Path(receipt.get('path') or '').resolve()
            with self.connect() as c:source_id=c.execute('SELECT source_id FROM chartplayers_sources WHERE video_id=?',(ident,)).fetchone()[0]
            expected_root=(bridge.root()/row['source_kind']/source_id).resolve()
            if not source.is_relative_to(expected_root) or not source.is_file():raise ValueError('保存文件缺失或不在该来源的下载目录')
            if not 0<source.stat().st_size<=8*1024**3 or not isinstance(receipt.get('sha256'),str):raise ValueError('保存文件大小或SHA记录无效')
            if receipt.get('file_bytes') is not None and receipt['file_bytes']!=source.stat().st_size:raise ValueError('保存文件字节数与记录不一致')
            expected=receipt.get('expected_player_duration_seconds')
            if expected is not None and (type(expected) not in (int,float) or not math.isfinite(expected) or expected<=0):raise ValueError('播放器时长记录无效')
            shutil.copyfile(source,target)
            sha=bridge.sha_file(target)
            if sha!=receipt['sha256']:raise ValueError('保存文件SHA不一致，不接入分析')
            info=bridge.full_probe(target,expected)
            duration=info.get('duration_seconds')
            if type(duration) not in (int,float) or not math.isfinite(duration) or duration<=0:raise ValueError('完整视频时长不可用')
            if bridge.sha_file(target)!=sha:raise ValueError('全轨校验期间文件发生变化')
            accepted={**receipt,'state':'validated','full_decode':True,'semantic_review':False,'qualified_gt':False,
                'validation':{'source_sha256':sha,'managed_file_sha256':sha,'managed_file':str(target),'managed_file_bytes':target.stat().st_size,'validator_component_sha256':bridge.sha_file(bridge.COMPONENT),'report':info,'legacy_record_preserved':receipt.get('component_validation_version')!='full-decode-v2'}}
            with self.connect() as c:c.execute('UPDATE chartplayers_sources SET receipt_json=? WHERE video_id=?',(json.dumps(accepted,ensure_ascii=False),ident))
            self.update(ident,stage='indexed',path=str(target),sha256=sha,duration=duration,error=None)
        except (ValueError,OSError) as exc:
            receipt={**receipt,'state':'validation_failed','full_decode':False,'semantic_review':False,'qualified_gt':False}
            with self.connect() as c:c.execute('UPDATE chartplayers_sources SET receipt_json=? WHERE video_id=?',(json.dumps(receipt,ensure_ascii=False),ident))
            self.update(ident,stage='validation_failed',error=str(exc) if isinstance(exc,ValueError) else '本地文件读取失败，不接入分析')

    def ensure_chartplayers_ready(self,row):
        receipt=row.get('chartplayers')
        if receipt is None:return
        from .chartplayers_bridge import sha_file
        validation=receipt.get('validation') or {}
        if not receipt.get('full_decode') or not row.get('path') or validation.get('managed_file')!=row['path'] or validation.get('managed_file_sha256')!=row['sha256'] or not Path(row['path']).is_file() or sha_file(row['path'])!=row['sha256']:
            raise ValueError('ChartPlayers文件未通过全轨完整性校验或指纹已变化')

    def probe(self, path):
        python = media_python()
        code = 'import av,json,sys; c=av.open(sys.argv[1]); assert c.streams.video,"no video stream"; f=next(c.decode(video=0)); print(json.dumps({"duration":c.duration/av.time_base if c.duration else None,"width":f.width,"height":f.height}))'
        r = subprocess.run([python,'-c',code,str(path)], capture_output=True,text=True,timeout=60)
        if r.returncode:
            raise ValueError('视频解码校验失败（需要PyAV运行环境）：'+r.stderr[-700:])
        return json.loads(r.stdout)
    def ingest(self, row):
        destdir = Path(row['root']) / row['id']
        destdir.mkdir(parents=True, exist_ok=True)
        part = destdir / 'video.partial'
        self.update(row['id'], stage='importing' if row['local_source'] else 'downloading', error=None)
        try:
            if row['local_source']:
                shutil.copyfile(row['local_source'],part)
            else:
                with requests.get(row['source_url'],stream=True,timeout=(10,30)) as r:
                    if r.status_code in (401,403):
                        self.update(row['id'],stage='auth_required',error='来源要求授权，请通过官方渠道取得视频后本地导入')
                        return
                    r.raise_for_status()
                    if 'text/html' in r.headers.get('Content-Type','').lower():
                        raise ValueError('来源返回HTML页面，未取得视频')
                    total = 0
                    with part.open('wb') as f:
                        for chunk in r.iter_content(1024*1024):
                            if self.stop_event.is_set():
                                raise RuntimeError('服务关闭，任务可重试')
                            total += len(chunk)
                            if total > 8*1024**3:
                                raise ValueError('视频超过8GiB下载上限')
                            f.write(chunk)
            info = self.probe(part)
            h = hashlib.sha256()
            with part.open('rb') as f:
                for chunk in iter(lambda:f.read(1024*1024),b''):
                    h.update(chunk)
            sha = h.hexdigest()
            with self.connect() as c:
                old = c.execute('SELECT path FROM videos WHERE sha256=? AND path IS NOT NULL LIMIT 1',(sha,)).fetchone()
            from .video_acquisition import reusable_blob
            if old and reusable_blob(self,old['path'],sha):
                part.unlink()
                target = Path(old['path'])
            else:
                suffix = Path(row['local_source'] or urlparse(row['source_url']).path).suffix.lower()
                target = destdir / ('video'+suffix)
                part.replace(target)
            self.update(row['id'], stage='indexed',path=str(target),sha256=sha,duration=info['duration'])
        except Exception as exc:
            self.update(row['id'],stage='failed',error=str(exc)[-1500:])
        finally:
            part.unlink(missing_ok=True)
    def queue_analysis(self, ident, start, end):
        row = self.get(ident)
        self.ensure_chartplayers_ready(row)
        if row['stage'] not in ('indexed','analyzed','failed') or not row['path']:
            raise ValueError('先完成视频下载或导入')
        if not 0 <= start < end or not row['duration'] or end > row['duration']:
            raise ValueError('分析区间须位于视频时长内')
        self.update(ident,stage='queued_analysis',start=start,end=end,error=None)
        return self.get(ident)
    def invoke_pipeline(self, row, out, start, end):
        self.ensure_chartplayers_ready(self.get(row['id']))
        pipeline = Path(os.environ.get('ZQ_VIDEO_PIPELINE','/Users/stone/Code/local-llm-benchmark/scripts/video_evidence/pipeline.py'))
        args = [media_python(),str(pipeline),'--video',row['path'],
                '--model',self.settings()['asr_model'],'--out',str(out),'--start',str(start),
                '--end',str(end),'--source-kind',row['source_kind']]
        out.parent.mkdir(parents=True,exist_ok=True)
        try:
            with (out.parent / (out.name+'.log')).open('w') as log:
                self.process = subprocess.Popen(args,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
                rc = self.process.wait()
            if rc:
                raise RuntimeError('证据流水线失败，查看分析日志：'+str(out.parent/(out.name+'.log')))
            return self.verify_output(out,row['sha256'],start,end)
        finally:
            self.process = None
    def verify_output(self, out, sha, start, end):
        manifest=json.loads((Path(out)/'pipeline.json').read_text())
        if manifest.get('status') not in ('completed','completed_silent') or manifest.get('video_sha256')!=sha:
            raise ValueError('流水线状态或视频指纹不匹配')
        if manifest.get('requested_seconds')!=[start,end]:raise ValueError('流水线区间不匹配')
        expected={'transcribe','scene_frames','align','rule_cues','gt_candidates'}
        stages=manifest.get('stages',[])
        if {r['name'] for r in stages}!=expected or any(r['exit_code']!=0 for r in stages):
            raise ValueError('五阶段执行证据不完整')
        bundle=json.loads((Path(out)/'evidence.json').read_text())
        if not bundle.get('video_binding_verified') or not bundle.get('transcript_video_binding_verified') or bundle['video_provenance']['video_sha256']!=sha:
            raise ValueError('证据同源绑定不匹配')
        if manifest['status']=='completed_silent':
            import importlib.util
            asr=bundle['asr_provenance']
            if asr.get('status')!='completed_silent' or bundle['transcript']['segments']:
                raise ValueError('静音证据与转写状态冲突')
            ref=asr['native_audio_audit'];proof_path=Path(ref['path']).resolve()
            if (not (Path(out)/'input-revision.json').is_file() and not proof_path.is_relative_to(Path(out).resolve())) or hashlib.sha256(proof_path.read_bytes()).hexdigest()!=ref['sha256']:
                raise ValueError('静音原始采样证据路径或指纹不匹配')
            validator=Path(os.environ.get('ZQ_VIDEO_PIPELINE','/Users/stone/Code/local-llm-benchmark/scripts/video_evidence/pipeline.py')).parent/'digital_silence.py'
            spec=importlib.util.spec_from_file_location('video_silence_validator',validator)
            module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
            proof=module.validate_proof(json.loads(proof_path.read_text()),sha,manifest.get('track_range_plan',{}).get('actual_audio_intersection_seconds',[start,end]))
            manifest=dict(manifest,native_audio_audit_proof=proof)
        revision_path=Path(out)/'input-revision.json'
        if revision_path.is_file():
            proof=json.loads(revision_path.read_text());parent=Path(proof['parent_directory'])
            parent_raw=(parent/'evidence.json').read_bytes()
            if hashlib.sha256(parent_raw).hexdigest()!=proof['parent_bundle_sha256'] or hashlib.sha256((Path(out)/'evidence.json').read_bytes()).hexdigest()!=proof['bundle_sha256']:
                raise ValueError('输入修订或父输入指纹不匹配')
            self.verify_output(parent,sha,start,end)
            original=json.loads(parent_raw);current=dict(bundle);current.pop('input_revision',None);original.pop('input_revision',None)
            parent_frames=original.pop('frames');revision_frames=current.pop('frames')
            if current!=original or len(revision_frames)!=len(parent_frames)+len(proof['added_frames']):raise ValueError('输入修订改变了非画面证据')
            for old,new in zip(parent_frames,revision_frames):
                if old['sha256']!=new['sha256'] or old['time_seconds']!=new['time_seconds']:raise ValueError('修订改变原帧绑定')
            supplement_raw=(Path(out)/'supplement-manifest.json').read_bytes()
            if hashlib.sha256(supplement_raw).hexdigest()!=proof['supplement_manifest_sha256']:raise ValueError('修订补帧清单指纹不匹配')
            supplement=json.loads(supplement_raw)
            if supplement['video_sha256']!=sha:raise ValueError('修订补帧视频绑定错误')
            metadata=bundle.get('input_revision',{})
            if metadata.get('parent_bundle_sha256')!=proof['parent_bundle_sha256'] or metadata.get('added_frames')!=proof['added_frames'] or any(metadata.get(key) is not False for key in ('audio_reviewed','semantic_reviewed','qualified_gt')):
                raise ValueError('输入修订来源元数据不匹配')
            if len(supplement['frames'])!=len(proof['added_frames']):raise ValueError('补帧清单与新增帧数不匹配')
            for i,(added,source_frame) in enumerate(zip(proof['added_frames'],supplement['frames']),start=len(parent_frames)):
                actual=revision_frames[i]
                if added['frame_id']!=i or added['sha256']!=actual['sha256'] or added['time_seconds']!=actual['time_seconds'] or source_frame['sha256']!=actual['sha256'] or source_frame['actual_seconds']!=actual['time_seconds'] or source_frame.get('status')!='extracted':
                    raise ValueError('新增帧与补帧清单或实际输入不匹配')
            for frame in revision_frames:
                p=Path(frame['path']).resolve()
                if not p.is_relative_to(Path(out).resolve()) or not start<=frame['time_seconds']<end or hashlib.sha256(p.read_bytes()).hexdigest()!=frame['sha256']:raise ValueError('修订帧文件或时间绑定不匹配')
            manifest=dict(manifest,input_revision=proof)
        return manifest
    def analyze(self, row):
        out = Path(row['root']) / row['id'] / ('analysis-'+uuid.uuid4().hex)
        self.update(row['id'],stage='analyzing',analysis_dir=str(out))
        try:
            self.invoke_pipeline(row,out,row['start'],row['end'])
            self.update(row['id'],stage='analyzed',error=None)
        except Exception as exc:
            self.update(row['id'],stage='failed',error=str(exc))
    def queue_full(self, ident, chunk_seconds=300, overlap_seconds=15):
        row = self.get(ident)
        self.ensure_chartplayers_ready(row)
        duration = row['duration']
        if not row['path'] or not row['sha256'] or not duration:
            raise ValueError('先完成视频索引，确保时长和指纹已校验')
        if not all(math.isfinite(v) for v in (duration,chunk_seconds,overlap_seconds)) or duration<=0 or chunk_seconds<=0 or not 0<=overlap_seconds<chunk_seconds:
            raise ValueError('分块时长须大于0，重叠须小于分块时长')
        intervals=[]; start=0.
        while start<duration:
            end=min(duration,start+chunk_seconds);intervals.append((start,end))
            if len(intervals)>10000:
                raise ValueError('分块数量超过10000，请增大分块时长')
            if end==duration:break
            following=end-overlap_seconds
            if following<=start:raise ValueError('时间精度无法推进分块')
            start=following
        with self.connect() as c:
            old=c.execute('SELECT id FROM full_runs WHERE video_id=? AND video_sha256=? AND chunk_seconds=? AND overlap_seconds=?',
                          (ident,row['sha256'],chunk_seconds,overlap_seconds)).fetchone()
            if old:
                run_id=old['id']
            else:
                run_id=uuid.uuid4().hex
                c.execute('INSERT INTO full_runs(id,video_id,video_sha256,duration,chunk_seconds,overlap_seconds) VALUES(?,?,?,?,?,?)',
                          (run_id,ident,row['sha256'],duration,chunk_seconds,overlap_seconds))
                for i,(start,end) in enumerate(intervals):
                    c.execute('INSERT INTO video_chunks(id,run_id,ordinal,start,end) VALUES(?,?,?,?,?)',
                              (uuid.uuid4().hex,run_id,i,start,end))
        return self.full_run(run_id)
    def track_plan(self, video, start, end):
        pipeline=Path(os.environ.get('ZQ_VIDEO_PIPELINE','/Users/stone/Code/local-llm-benchmark/scripts/video_evidence/pipeline.py'))
        result=subprocess.run([media_python(),str(pipeline.parent/'track_ranges.py'),'--video',str(video),'--start',str(start),'--end',str(end)],capture_output=True,text=True,timeout=30)
        if result.returncode:raise ValueError('无法核对原生音视频轨道范围')
        return json.loads(result.stdout)

    def import_completed_plan(self, plan_path, failed_attempt_dirs=None, allow_partial_attempts=False):
        """Attach existing outputs after validation; never enqueue ASR or trust plan completion flags."""
        plan_file=Path(plan_path).expanduser().resolve();raw=plan_file.read_bytes();plan=json.loads(raw)
        source=Path(plan['video_path']).resolve();h=hashlib.sha256()
        with source.open('rb') as f:
            for part in iter(lambda:f.read(1024*1024),b''):h.update(part)
        sha=h.hexdigest();duration=plan['duration_seconds'];kind=plan['source_kind']
        if sha!=plan['video_sha256']:raise ValueError('原视频指纹与完成计划不匹配')
        info=self.probe(source)
        if not math.isfinite(duration) or duration<=0 or abs(info['duration']-duration)>0.01:
            raise ValueError('原视频实际时长与计划不匹配')
        if kind not in ('course_video','weekly_video','daily_video'):raise ValueError('来源类型无效')
        chunk_seconds=plan['chunk_seconds'];overlap=plan['overlap_seconds']
        if not all(math.isfinite(v) for v in (chunk_seconds,overlap)) or not 0<=overlap<chunk_seconds:raise ValueError('分块参数无效')
        expected=[];start=0.
        while start<duration:
            end=min(duration,start+chunk_seconds);expected.append([start,end])
            if len(expected)>10000:raise ValueError('分块过多')
            if end==duration:break
            following=end-overlap
            if following<=start:raise ValueError('分块无法推进')
            start=following
        chunks=plan['chunks'];validated=[];executed_intervals=[]
        source_track=self.track_plan(source,0.,duration) if allow_partial_attempts else None
        if len(chunks)!=len(expected):raise ValueError('完成计划分块不完整')
        failed_attempt_dirs=failed_attempt_dirs or {}
        if set(failed_attempt_dirs)-{str(i) for i in range(len(chunks))}:raise ValueError('旧失败分块序号无效')
        for i,(item,interval) in enumerate(zip(chunks,expected)):
            executed=[item['start'],item['end']]
            if item['chunk_id']!=i or (executed!=interval and not (allow_partial_attempts and interval[0]<=executed[0]<executed[1]<=interval[1])):raise ValueError('分块序号或区间不匹配')
            executed_intervals.append(executed)
            out=Path(item['evidence_path']).resolve().parent
            if Path(item['pipeline_path']).resolve()!=out/'pipeline.json':raise ValueError('流水线与证据目录不一致')
            manifest=self.verify_output(out,sha,*executed);history=[]
            for directory in failed_attempt_dirs.get(str(i),[]):
                old=Path(directory).resolve();failure=json.loads((old/'pipeline.json').read_text())
                if failure.get('status')!='failed' or failure.get('requested_seconds')!=interval or Path(failure['video']).resolve()!=source:
                    raise ValueError('旧失败来源或区间不匹配')
                if not failure.get('stages') or not any(stage['exit_code']!=0 for stage in failure['stages']):raise ValueError('旧失败缺少执行记录')
                asr=old/'asr/provenance.json'
                if asr.is_file():
                    provenance=json.loads(asr.read_text())
                    if provenance.get('video_sha256')!=sha or provenance.get('requested_seconds')!=interval:raise ValueError('旧失败转写指纹不匹配')
                history.append((str(old),'failed',item.get('previous_failed_attempt',{}).get('error') or failure.get('failed_stage')))
            validated.append((str(out),manifest['status'],history))
        root=self.settings()['root']
        with self.connect() as c:
            row=c.execute('SELECT * FROM videos WHERE local_source=?',(str(source),)).fetchone()
            if row:
                ident=row['id']
                if row['sha256']!=sha or row['source_kind']!=kind:raise ValueError('已有来源绑定冲突')
            else:
                ident=uuid.uuid4().hex
                c.execute("INSERT INTO videos(id,local_source,source_kind,stage,sha256,path,duration,root) VALUES(?,?,?,'indexed',?,?,?,?)",(ident,str(source),kind,sha,str(source),duration,root))
            existing=c.execute('SELECT id FROM full_runs WHERE video_id=? AND video_sha256=? AND chunk_seconds=? AND overlap_seconds=?',(ident,sha,chunk_seconds,overlap)).fetchone()
            if existing:
                run_id=existing['id']
                saved=list(c.execute('SELECT * FROM video_chunks WHERE run_id=? ORDER BY ordinal',(run_id,)))
                if len(saved)!=len(validated) or any(r['analysis_dir']!=v[0] or r['stage']!=v[1] for r,v in zip(saved,validated)):
                    raise ValueError('已有分块执行来源不同，拒绝覆盖历史')
                for r,(_,_,history) in zip(saved,validated):
                    saved_history={(a['analysis_dir'],a['stage']) for a in c.execute('SELECT * FROM chunk_attempts WHERE chunk_id=?',(r['id'],))}
                    if any((directory,state) not in saved_history for directory,state,_ in history):raise ValueError('已有尝试历史不同，拒绝静默丢弃')
            else:
                run_id=uuid.uuid4().hex
                c.execute('INSERT INTO full_runs(id,video_id,video_sha256,duration,chunk_seconds,overlap_seconds) VALUES(?,?,?,?,?,?)',(run_id,ident,sha,duration,chunk_seconds,overlap))
                for i,(out,stage,history) in enumerate(validated):
                    chunk_id=uuid.uuid4().hex
                    c.execute('INSERT INTO video_chunks(id,run_id,ordinal,start,end,stage,attempts,analysis_dir) VALUES(?,?,?,?,?,?,?,?)',(chunk_id,run_id,i,*expected[i],stage,len(history)+1,out))
                    c.execute('UPDATE video_chunks SET executed_start=?,executed_end=? WHERE id=?',(*executed_intervals[i],chunk_id))
                    for directory,state,error in history+[(out,stage,None)]:
                        c.execute('INSERT INTO chunk_attempts(id,chunk_id,analysis_dir,stage,error) VALUES(?,?,?,?,?)',(uuid.uuid4().hex,chunk_id,directory,state,error))
            c.execute('INSERT OR REPLACE INTO settings VALUES(?,?)',('import-plan:'+run_id,json.dumps({'path':str(plan_file),'sha256':hashlib.sha256(raw).hexdigest(),'video_path':str(source),'source_track_range_plan':source_track,'outputs':[{'directory':out,'pipeline_sha256':hashlib.sha256((Path(out)/'pipeline.json').read_bytes()).hexdigest(),'evidence_sha256':hashlib.sha256((Path(out)/'evidence.json').read_bytes()).hexdigest(),'failed_attempts':[{'directory':directory,'pipeline_sha256':hashlib.sha256((Path(directory)/'pipeline.json').read_bytes()).hexdigest()} for directory,_,_ in history]} for out,_,history in validated]},ensure_ascii=False)))
        return self.full_run(run_id)

    def full_run(self, ident):
        with self.connect() as c:
            run=c.execute('SELECT * FROM full_runs WHERE id=?',(ident,)).fetchone()
            if not run:raise KeyError(ident)
            run=dict(run)
            chunks=[dict(r) for r in c.execute('SELECT * FROM video_chunks WHERE run_id=? ORDER BY ordinal',(ident,))]
            attempts=[dict(r) for r in c.execute('SELECT a.* FROM chunk_attempts a JOIN video_chunks c ON c.id=a.chunk_id WHERE c.run_id=? ORDER BY a.rowid',(ident,))]
        for chunk in chunks:chunk['input_revisions']=self.revisions(chunk['id'])
        with self.connect() as c:
            binding=c.execute('SELECT value FROM settings WHERE key=?',('import-plan:'+ident,)).fetchone()
        import_provenance=json.loads(binding['value']) if binding else None
        source_track=(import_provenance or {}).get('source_track_range_plan')
        no_audio=list(source_track['no_audio_track_video_intervals']) if source_track else []
        if source_track:
            audio_start,audio_end=source_track['native_audio_seconds']
            for chunk in chunks:
                left=max(chunk['start'],audio_start);right=min(chunk['end'],audio_end)
                chunk['native_audio_intersection_seconds']=[left,right] if left<right else None
        covered=[]; video_covered=[]; rejected=[]; silent=[]; transcribed=[]; gaps=[]; native_zero=[]
        for chunk in chunks:
            if chunk['stage'] not in ('completed','completed_silent'):continue
            try:
                executed=[chunk['executed_start'] if chunk['executed_start'] is not None else chunk['start'],chunk['executed_end'] if chunk['executed_end'] is not None else chunk['end']]
                manifest=self.verify_output(chunk['analysis_dir'],run['video_sha256'],*executed)
                chunk['executed_seconds']=executed
                chunk['requested_video_seconds']=[chunk['start'],chunk['end']]
            except (OSError,ValueError,KeyError,TypeError) as exc:
                rejected.append({'chunk_id':chunk['id'],'error':str(exc)});continue
            # The ledger counts only successfully bound pipeline intervals, not planned time.
            track=manifest.get('track_range_plan');interval=manifest.get('five_stage_processed_seconds',executed)
            if track:
                if track['requested_video_seconds']!=executed or interval!=track['actual_audio_intersection_seconds']:raise ValueError('音视频轨道与执行范围不匹配')
                no_audio.extend(track['no_audio_track_video_intervals'])
            if video_covered and executed[0]<=video_covered[-1][1]:video_covered[-1][1]=max(video_covered[-1][1],executed[1])
            else:video_covered.append(list(executed))
            if manifest['status']=='completed_silent':
                silent.append(interval)
                proof=manifest['native_audio_audit_proof'];rate=proof['sample_rate']
                gaps.extend([[a/rate,b/rate] for a,b in proof['missing_sample_intervals']])
                native_zero.extend([[a/rate,b/rate] for a,b in proof['observed_sample_intervals']])
            else:
                transcribed.append(interval)
                gaps.extend(manifest.get('native_sample_time_gaps',[]))
            if interval is None:continue
            if covered and interval[0]<=covered[-1][1]:covered[-1][1]=max(covered[-1][1],interval[1])
            else:covered.append(list(interval))
        seconds=sum(end-start for start,end in covered)
        complete=bool(chunks) and not rejected and all(c['stage'] in ('completed','completed_silent') for c in chunks) and seconds>=run['duration']-1e-6
        if complete:status='completed'
        elif any(c['stage']=='running' for c in chunks):status='running'
        elif any(c['stage']=='pending' for c in chunks):status='queued'
        else:status='partial' if seconds else 'failed'
        run.update(status=status,chunks=chunks,attempts=attempts,processed_intervals=covered,actual_processed_seconds=seconds,
                   full_video_analysis_completed=complete,rejected_completed_chunks=rejected,audio_reviewed=False,semantic_reviewed=False,qualified_GT_count=0,
                   coverage_scope='成功执行并同源绑定的流水线区间；不表示每个音节已转写或人工复核',
                   overlapping_candidates_require_review=True,model_status='disabled',
                   silent_processed_intervals=silent,transcribed_processed_intervals=transcribed,
                   unmeasured_native_sample_time_gaps=gaps,measured_digital_zero_intervals=native_zero,
                   native_audio_sample_coverage_verified=False if gaps or no_audio else (None if transcribed else bool(silent) and complete))
        with self.connect() as c:
            binding=c.execute('SELECT value FROM settings WHERE key=?',('import-plan:'+ident,)).fetchone()
        run['import_provenance']=import_provenance
        def missing_intervals(intervals):
            result=[];cursor=0.
            for start,end in intervals:
                if start>cursor:result.append([cursor,start])
                cursor=max(cursor,end)
            if cursor<run['duration']:result.append([cursor,run['duration']])
            return result
        run.update(video_processed_intervals=video_covered,video_processed_seconds=sum(b-a for a,b in video_covered),
                   missing_five_stage_intervals=missing_intervals(covered),missing_video_intervals=missing_intervals(video_covered),
                   no_audio_track_video_intervals=no_audio,source_track_range_plan=source_track,
                   full_video_request_processing_completed=not missing_intervals(video_covered) and not rejected)
        return run
    def full_runs(self, video_id=None):
        with self.connect() as c:
            ids=[r['id'] for r in c.execute('SELECT id FROM full_runs'+(' WHERE video_id=?' if video_id else '')+' ORDER BY rowid DESC',
                                          (video_id,) if video_id else ())]
        return [self.full_run(i) for i in ids]
    def resume_full(self, ident):
        run=self.full_run(ident)
        with self.connect() as c:
            for rejected in run['rejected_completed_chunks']:
                c.execute("UPDATE video_chunks SET stage='pending',error='证据损坏，保留历史并重新提取' WHERE id=?",(rejected['chunk_id'],))
            # Never overwrite completed evidence. Every retry gets a new output directory.
            c.execute("UPDATE video_chunks SET stage='pending',error=NULL WHERE run_id=? AND stage='failed'",(ident,))
        return self.full_run(ident)
    def chunk(self, ident):
        with self.connect() as c:
            item=c.execute('SELECT * FROM video_chunks WHERE id=?',(ident,)).fetchone()
        if not item:raise KeyError(ident)
        return dict(item)
    def tick_full(self):
        with self.connect() as c:
            item=c.execute("SELECT c.*,r.video_id,r.video_sha256 FROM video_chunks c JOIN full_runs r ON r.id=c.run_id WHERE c.stage='pending' ORDER BY r.rowid,c.ordinal LIMIT 1").fetchone()
            if not item:return False
            item=dict(item)
            changed=c.execute("UPDATE video_chunks SET stage='running',attempts=attempts+1 WHERE id=? AND stage='pending'",(item['id'],)).rowcount
            if changed!=1:return False
            row=self.get(item['video_id'])
            out=Path(row['root'])/row['id']/('chunk-'+uuid.uuid4().hex)
            attempt_id=uuid.uuid4().hex
            c.execute("INSERT INTO chunk_attempts(id,chunk_id,analysis_dir,stage) VALUES(?,?,?,'running')",(attempt_id,item['id'],str(out)))
            c.execute('UPDATE video_chunks SET analysis_dir=? WHERE id=?',(str(out),item['id']))
        stage='completed';error=None
        try:
            if row['sha256']!=item['video_sha256']:raise ValueError('全片计划与视频指纹不一致')
            manifest=self.invoke_pipeline(row,out,item['start'],item['end'])
            stage=manifest['status']
        except Exception as exc:
            stage='failed';error=str(exc)
        with self.connect() as c:
            c.execute('UPDATE video_chunks SET stage=?,error=? WHERE id=?',(stage,error,item['id']))
            c.execute('UPDATE chunk_attempts SET stage=?,error=? WHERE id=?',(stage,error,attempt_id))
        return True
    def revisions(self, chunk_id):
        self.chunk(chunk_id)
        with self.connect() as c:rows=[dict(r) for r in c.execute('SELECT * FROM input_revisions WHERE chunk_id=? ORDER BY rowid',(chunk_id,))]
        for row in rows:
            proof=json.loads((Path(row['analysis_dir'])/'input-revision.json').read_text())
            row['added_frames']=proof['added_frames']
        return rows

    def supplement_frames(self, chunk_id, manifest_path):
        chunk=self.chunk(chunk_id);run=self.full_run(chunk['run_id']);row=self.get(run['video_id'])
        previous=self.revisions(chunk_id)
        parent=Path(previous[-1]['analysis_dir'] if previous else chunk['analysis_dir'])
        parent_raw=(parent/'evidence.json').read_bytes();evidence=json.loads(parent_raw)
        self.verify_output(parent,row['sha256'],*evidence['interval_seconds'])
        manifest_file=Path(manifest_path).expanduser().resolve();manifest_raw=manifest_file.read_bytes();manifest=json.loads(manifest_raw)
        if manifest.get('video_sha256')!=row['sha256']:raise ValueError('补帧原视频指纹不匹配')
        h=hashlib.sha256()
        with Path(row['path']).open('rb') as f:
            for part in iter(lambda:f.read(1024*1024),b''):h.update(part)
        if h.hexdigest()!=row['sha256']:raise ValueError('本地原视频已改变')
        frames=manifest.get('frames');validated=[]
        if not isinstance(frames,list) or not frames:raise ValueError('补帧列表为空或无效')
        existing={(f['sha256'],f['time_seconds']) for f in evidence['frames']}
        for item in frames:
            time=item['actual_seconds'];path=Path(item['path']).resolve();raw=path.read_bytes()
            if not isinstance(time,(int,float)) or isinstance(time,bool) or not math.isfinite(time) or not 0<=time<row['duration'] or not chunk['start']<=time<chunk['end'] or not evidence['interval_seconds'][0]<=time<evidence['interval_seconds'][1]:raise ValueError('补帧实际时间不在视频或对应块实际证据范围')
            if item.get('status')!='extracted' or hashlib.sha256(raw).hexdigest()!=item['sha256']:raise ValueError('补帧文件指纹或状态不匹配')
            from PIL import Image
            import io
            with Image.open(io.BytesIO(raw)) as image:image.verify()
            if (item['sha256'],time) in existing:raise ValueError('补帧重复，拒绝重复加入')
            existing.add((item['sha256'],time));validated.append((item,path,raw))
        revision_id=uuid.uuid4().hex;output=self.db.parent/'video-input-revisions'/revision_id
        output.parent.mkdir(parents=True,exist_ok=True)
        try:
            shutil.copytree(parent,output)
            for frame in evidence['frames']:
                old=Path(frame['path']).resolve()
                if not old.is_relative_to(parent.resolve()):raise ValueError('父帧路径不在证据目录')
                frame['path']=str(output/old.relative_to(parent.resolve()))
            additions=[]
            for item,path,raw in validated:
                frame_id=len(evidence['frames']);target=output/('supplement-'+str(frame_id)+path.suffix.lower());target.write_bytes(raw)
                frame={'path':str(target.resolve()),'time_seconds':item['actual_seconds'],'sha256':item['sha256']}
                evidence['frames'].append(frame);additions.append(dict(frame,frame_id=frame_id,source_path=str(path),manifest_path=str(manifest_file)))
            evidence['input_revision']={'id':revision_id,'parent_bundle_sha256':hashlib.sha256(parent_raw).hexdigest(),'supplement_manifest_sha256':hashlib.sha256(manifest_raw).hexdigest(),'added_frames':additions,'audio_reviewed':False,'semantic_reviewed':False,'qualified_gt':False}
            bundle_raw=json.dumps(evidence,ensure_ascii=False,indent=2).encode();(output/'evidence.json').write_bytes(bundle_raw)
            (output/'supplement-manifest.json').write_bytes(manifest_raw)
            proof={'id':revision_id,'parent_directory':str(parent.resolve()),'parent_bundle_sha256':hashlib.sha256(parent_raw).hexdigest(),'bundle_sha256':hashlib.sha256(bundle_raw).hexdigest(),'supplement_manifest_sha256':hashlib.sha256(manifest_raw).hexdigest(),'added_frames':additions}
            (output/'input-revision.json').write_text(json.dumps(proof,ensure_ascii=False,indent=2))
            self.verify_output(output,row['sha256'],*evidence['interval_seconds'])
            with self.connect() as c:
                latest=c.execute('SELECT bundle_sha256 FROM input_revisions WHERE chunk_id=? ORDER BY rowid DESC LIMIT 1',(chunk_id,)).fetchone()
                if latest and latest['bundle_sha256']!=proof['parent_bundle_sha256']:raise ValueError('输入版本已并发改变，请重新提交')
                c.execute('INSERT INTO input_revisions(id,chunk_id,parent_bundle_sha256,bundle_sha256,analysis_dir,manifest_path,manifest_sha256) VALUES(?,?,?,?,?,?,?)',(revision_id,chunk_id,proof['parent_bundle_sha256'],proof['bundle_sha256'],str(output.resolve()),str(manifest_file),proof['supplement_manifest_sha256']))
            return {'revision':proof,'chunk_id':chunk_id,'revisions':self.revisions(chunk_id),'model_requests_sent':0,'qualified_GT_count':0}
        except Exception:
            shutil.rmtree(output,ignore_errors=True);raise

    def refresh_chunk_frames(self, chunk_id, step=2., fallback=30., local_threshold=.025, min_spacing=4.):
        chunk=self.chunk(chunk_id);run=self.full_run(chunk['run_id']);row=self.get(run['video_id'])
        if chunk['stage'] not in ('completed','completed_silent'):raise ValueError('先完成分块证据')
        if not all(math.isfinite(v) for v in (step,fallback,local_threshold,min_spacing)) or not .5<=step<=30 or not step<=fallback<=120 or not 0<local_threshold<=1 or not 0<=min_spacing<=fallback:raise ValueError('提帧参数无效')
        pipeline=Path(os.environ.get('ZQ_VIDEO_PIPELINE','/Users/stone/Code/local-llm-benchmark/scripts/video_evidence/pipeline.py'))
        out=self.db.parent/'video-frame-refreshes'/uuid.uuid4().hex
        command=[media_python(),str(pipeline.parent/'scene_frames.py'),'--video',row['path'],'--out',str(out),'--start',str(chunk['executed_start'] if chunk['executed_start'] is not None else chunk['start']),'--end',str(chunk['executed_end'] if chunk['executed_end'] is not None else chunk['end']),
                 '--strategy','hybrid','--step',str(step),'--fallback',str(fallback),'--local-threshold',str(local_threshold),'--min-spacing',str(min_spacing)]
        out.parent.mkdir(parents=True,exist_ok=True)
        try:result=subprocess.run(command,capture_output=True,text=True,timeout=600)
        except subprocess.TimeoutExpired as exc:raise ValueError('提帧超时，不创建成功输入版本') from exc
        log_path=out.parent/(out.name+'.execution.json')
        log_path.write_text(json.dumps({'command':command,'exit_code':result.returncode,'stdout':result.stdout,'stderr':result.stderr,'ASR_invoked':False,'model_invoked':False},ensure_ascii=False,indent=2))
        if result.returncode:raise ValueError('提帧失败，执行日志已保留')
        manifest=json.loads((out/'manifest.json').read_text())
        if manifest['video_sha256']!=row['sha256']:raise ValueError('重新提帧原视频指纹不匹配')
        previous=self.revisions(chunk_id);parent=Path(previous[-1]['analysis_dir'] if previous else chunk['analysis_dir'])
        evidence=json.loads((parent/'evidence.json').read_text());existing={(f['sha256'],f['time_seconds']) for f in evidence['frames']}
        all_frames=manifest['frames'];frames=[f for f in all_frames if not any(f.get('sha256')==sha and abs(f.get('actual_seconds',float('inf'))-time)<=.001 for sha,time in existing)]
        manifest['frames']=frames;manifest['selection_manifest_path']=str((out/'manifest.json').resolve())
        supplemental=out/'supplement-input.json';supplemental.write_text(json.dumps(manifest,ensure_ascii=False,indent=2))
        revision=self.supplement_frames(chunk_id,str(supplemental)) if frames else None
        report=json.loads((out/'scene_candidates.json').read_text());receipt={'chunk_id':chunk_id,'output_directory':str(out.resolve()),'selection_report':report,
            'selected_frames':len(all_frames),'existing_frame_dedup_rule':'same_image_sha256_and_timestamp_within_1ms_for_legacy_rounding','exact_existing_frame_duplicates':len(all_frames)-len(frames),'added_frames':len(frames),'revision':revision,
            'ASR_invoked':False,'model_requests_sent':0,'qualified_GT_count':0,'audio_reviewed':False,'semantic_reviewed':False,
            'strategy_script_sha256':hashlib.sha256((pipeline.parent/'scene_frames.py').read_bytes()).hexdigest()}
        (out/'web-refresh-receipt.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2));return receipt

    def prepare_full_model_inputs(self, ident):
        """Prepare separately bounded block requests and aggregate provenance without HTTP."""
        run=self.full_run(ident)
        if not run['full_video_analysis_completed']:raise ValueError('全片分块证据尚未完整校验')
        output=self.db.parent/'video-model-input-previews'/uuid.uuid4().hex;output.mkdir(parents=True)
        cfg=self.model_queue.settings();blocks=[];segments=[];provided=[];omitted=[];offsets=[]
        for chunk in run['chunks']:
            job=self.queue_chunk_model_review(chunk['id'])
            dest=output/str(chunk['ordinal']);dest.mkdir()
            self.model_queue.payload(job,cfg,dest)
            data=json.loads((dest/'input-manifest.json').read_text())
            scope={'chunk_id':chunk['id'],'ordinal':chunk['ordinal'],'bundle_sha256':job['bundle_sha256']}
            blocks.append(dict(scope,input_manifest=str(dest/'input-manifest.json'),request_path=str(dest/'request.json'),interval_seconds=data['interval_seconds'],input_revision=data.get('input_revision')))
            segments.extend(dict(scope,**segment) for segment in data['segments'])
            provided.extend(dict(scope,**frame) for frame in data['provided_frames'])
            omitted.extend(dict(scope,frame_id=frame_id) for frame_id in data['omitted_frame_ids'])
            offsets.extend(dict(scope,**offset) for offset in data['segment_frame_offsets'])
        report={'run_id':ident,'video_sha256':run['video_sha256'],'actual_processed_seconds':run['actual_processed_seconds'],
            'native_audio_sample_coverage_verified':run['native_audio_sample_coverage_verified'],
            'audio_reviewed':False,'semantic_reviewed':False,'qualified_GT_count':0,'model_requests_sent':0,
            'preparation_only':True,'aggregation_kind':'chunk_scoped_inputs_not_one_unbounded_model_request',
            'overlap_segments_retained':True,'omission_scope':'only_previously_extracted_frames_not_selected; does_not_measure_unextracted_key_frames',
            'key_visual_coverage_verified':False,'temporal_proximity_proves_semantic_alignment':False,'frame_selection_policy':'first_N_per_chunk','max_frames_per_chunk':cfg['max_frames'],
            'blocks':blocks,'segments':segments,'provided_frames':provided,'omitted_frames':omitted,'segment_frame_offsets':offsets,
            'association_kind':'nearest_timestamp_only_not_verified_contemporaneous',
            'max_absolute_frame_delta_seconds':max((abs(o['delta_from_segment_start_seconds']) for o in offsets),default=None)}
        report_path=output/'aggregate-input-manifest.json';report['manifest_path']=str(report_path)
        report_path.write_text(json.dumps(report,ensure_ascii=False,indent=2));return report

    def queue_model_review(self, ident):
        row=self.get(ident)
        if row['stage']!='analyzed':raise ValueError('先完成区间证据提取')
        return self.model_queue.enqueue(ident,Path(row['analysis_dir'])/'evidence.json')
    def queue_chunk_model_review(self, ident):
        chunk=self.chunk(ident)
        if chunk['stage'] not in ('completed','completed_silent'):raise ValueError('先完成分块证据提取')
        run=self.full_run(chunk['run_id'])
        revisions=self.revisions(ident)
        directory=revisions[-1]['analysis_dir'] if revisions else chunk['analysis_dir']
        if revisions and hashlib.sha256((Path(directory)/'evidence.json').read_bytes()).hexdigest()!=revisions[-1]['bundle_sha256']:raise ValueError('已保存修订输入指纹改变')
        return self.model_queue.enqueue(run['video_id'],Path(directory)/'evidence.json')
    def retry(self, ident):
        row = self.get(ident)
        if row.get('chartplayers'):raise ValueError('请刷新采集状态或明确提交文件校验，不自动重发媒体请求')
        if row['stage'] not in ('failed','auth_required'):
            raise ValueError('只有失败或需授权任务可重试')
        stage = 'queued_analysis' if row['path'] and row['end'] is not None else ('queued_import' if row['local_source'] else 'queued_download')
        self.update(ident,stage=stage,error=None)
        return self.get(ident)
    def tick(self):
        with self.connect() as c:
            # Finish pending downloads/imports before starting offline analysis.
            row = c.execute("SELECT * FROM videos WHERE stage IN ('queued_import','queued_download','queued_analysis','queued_validation') ORDER BY CASE source_kind WHEN 'weekly_video' THEN 0 WHEN 'daily_video' THEN 1 ELSE 2 END,CASE WHEN stage='queued_analysis' THEN 1 ELSE 0 END,created,rowid LIMIT 1").fetchone()
            if not row:
                row = None
            else:
                row = dict(row)
            if row:
                result = c.execute("UPDATE videos SET stage='claimed' WHERE id=? AND stage=?", (row['id'],row['stage']))
                if result.rowcount != 1:
                    return False
        if not row:
            return self.tick_full()
        row=self.get(row['id']) | {'stage':row['stage']}
        if row['stage']=='queued_validation':
            self.verify_chartplayers(row)
        elif row['stage'] == 'queued_analysis':
            self.analyze(row)
        else:
            self.ingest(row)
        return True
    def recover(self):
        with self.connect() as c:
            c.execute("UPDATE chunk_attempts SET stage='interrupted',error='服务中断，保留原输出，另目录继续' WHERE stage='running'")
            c.execute("UPDATE video_chunks SET stage='pending',error='服务中断，等待继续' WHERE stage='running'")
            c.execute("UPDATE videos SET stage='failed',error='上次服务中断，可重试' WHERE stage IN ('claimed','downloading','importing','analyzing','validating')")
    def start(self):
        if self.thread and self.thread.is_alive():
            return
        self.stop_event.clear()
        self.recover()
        with self.connect() as c:
            c.execute("UPDATE videos SET stage='failed',error='上次服务中断，可重试' WHERE stage IN ('claimed','downloading','importing','analyzing','validating')")
        def work():
            while not self.stop_event.is_set():
                try:
                    if self.tick():
                        continue
                except Exception:
                    import logging
                    logging.getLogger(__name__).exception('视频任务队列失败')
                self.stop_event.wait(1)
        self.thread = threading.Thread(target=work,daemon=True,name='video-evidence-worker')
        self.thread.start()
        self.model_queue.start()
    def stop(self):
        self.stop_event.set()
        if self.process and self.process.poll() is None:
            try:
                os.killpg(self.process.pid,signal.SIGTERM)
            except ProcessLookupError:
                pass
        if self.thread:
            self.thread.join(timeout=35)
        if self.model_queue.thread:
            self.model_queue.thread.join(timeout=5)

_store = None
def store():
    global _store
    expected = Path(config.DB_PATH).parent / 'video_research.db'
    if _store is None or _store.db != expected:
        if _store is not None:
            _store.stop()
        _store = VideoStore(db=expected)
    return _store
