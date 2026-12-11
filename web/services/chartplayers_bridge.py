"""Companion state and source registration bridge. No browser secrets or media URLs."""
import hashlib,json,os,re,socket,subprocess
from pathlib import Path
from urllib.parse import urlsplit,parse_qs,urlencode
DEFAULT_ROOT=Path('/Users/stone/Documents/Work/交易体系研究/原始资料/视频下载器')
COMPONENT=Path('/Users/stone/Code/chartplayers-downloader/downloader.py')
VERSION='chartplayers-local-state-v1'

def root():return Path(os.environ.get('ZQ_CHARTPLAYERS_ROOT',DEFAULT_ROOT)).resolve()
def identity(url):
    try:u=urlsplit(url)
    except ValueError:raise ValueError('ChartPlayers链接格式无效')
    if (u.hostname or '').lower() not in ('chartplayers.com','www.chartplayers.com'):return None
    values=parse_qs(u.query)
    vid=(values.get('video_id') or [None])[0]
    try:port=u.port
    except ValueError:raise ValueError('ChartPlayers链接端口无效')
    if u.scheme!='https' or u.username or u.password or port not in (None,443) or u.path!='/detail' or set(values)!={'video_id'} or len(values['video_id'])!=1 or not re.fullmatch(r'[A-Za-z0-9_-]{1,128}',vid or '') or u.fragment:
        raise ValueError('请提供 https://www.chartplayers.com/detail?video_id=... 页面链接，不接收媒体签名地址或授权参数')
    return vid,'https://www.chartplayers.com/detail?'+urlencode({'video_id':vid})

def safe_diagnostics(value):
    if not isinstance(value,dict):return {}
    out={k:v for k,v in value.items() if k in ('http_status','response_bytes','utf8_text','standard_hls_header','html_like') and type(v) in (int,bool)}
    if value.get('json_body_binary_signature') in ('gzip','zip','bzip2','xz','zstd','ebml','zlib_header_candidate','iso_bmff','hls_text','unrecognized_signature'):out['json_body_binary_signature']=value['json_body_binary_signature']
    return out

def online():
    try:
        with socket.create_connection(('127.0.0.1',int(os.environ.get('ZQ_CHARTPLAYERS_PORT','8793'))),timeout=.25):return True
    except (OSError,ValueError):return False

def snapshot(vid,page_url,kind):
    state=root()/'download-state.json'
    if not state.is_file():return {'state':'component_offline','component_online':online(),'capture_observed':False,'file_saved':False,'full_decode':False,'semantic_review':False,'qualified_gt':False,'reason':'下载组件状态尚未就绪；请启动本地组件并完成扩展授权'}
    try:
        if state.stat().st_size>16*1024**2:raise ValueError()
        data=json.loads(state.read_text())
        matches=[r for r in data['rows'] if r.get('video_id')==vid]
        if len(matches)!=1:return {'state':'source_not_registered','component_online':online(),'capture_observed':False,'file_saved':False,'full_decode':False,'semantic_review':False,'qualified_gt':False,'reason':'下载组件未登记这个来源；需在组件添加来源，不自动启动批量'}
        row=matches[0]
        bound=identity(row.get('page_url',''))
        if not bound or bound[1]!=page_url or row.get('source_kind')!=kind:raise ValueError()
        capture_count=row.get('capture_count',0)
        saved=row.get('path') is not None and bool(row.get('sha256'))
        status=row.get('status');active=online()
        mapping={'pending_capture':'awaiting_capture','queued':'capture_queued','downloading':'capturing','blocked':'capture_blocked','failed':'capture_failed','downloaded':'file_saved','downloaded_unverified':'file_saved'}
        stage=mapping.get(status,'awaiting_capture')
        if not active and not saved:stage='component_offline'
        http=(row.get('last_response_diagnostics') or {}).get('http_status')
        if http in (401,403):stage='auth_required'
        # Whitelist only local receipt data, never observations or signed URLs.
        return {'state':stage,'component_online':active,'capture_observed':type(capture_count)==int and capture_count>0,'capture_count':capture_count if type(capture_count)==int else 0,'file_saved':saved,'full_decode':False,'semantic_review':False,'qualified_gt':False,
                'version':VERSION,'source_id':vid,'canonical_page_url':page_url,'source_kind':kind,'date':row.get('date'),'queue_order':row.get('queue_order'),'download_status':status,
                'component_validation_version':row.get('media_validation_version','legacy-first-frame-v1' if saved else None),
                'component_full_decode_reported':row.get('full_media_decode_verified') is True,
                'component_complete_media_reported':row.get('complete_media_qualified') is True,
                'component_source_duration_coverage_reported':row.get('source_duration_coverage_verified') is True,
                'component_track_statistics':[{k:t.get(k) for k in ('stream_index','type','frames','samples','first_seconds','end_seconds','missing_timestamps','timestamp_regressions','max_gap_seconds','declared_end_seconds')} for t in (row.get('tracks') or [])],
                'attempt_history':[{k:a.get(k) for k in ('time','kind','status')} | {'http_status':(a.get('response_diagnostics') or {}).get('http_status')} for a in (row.get('attempt_history') or [])[-10:]],
                'response_diagnostics':safe_diagnostics(row.get('last_response_diagnostics')),
                'audio_visual_sync_verified':False,'source_completeness_verified':False,
                'path':row.get('path') if saved else None,'sha256':row.get('sha256') if saved else None,
                'file_bytes':row.get('file_bytes'),'expected_player_duration_seconds':row.get('expected_player_duration_seconds'),
                'reason':{'awaiting_capture':'请在已授权Chrome扩展中打开此录像并正常播放；不读取登录凭据','component_offline':'本地下载组件离线，元数据不代表文件已保存','capture_blocked':'已观察请求，但组件无法保存完整媒体；受保护或非标准媒体仍待适配','auth_required':'媒体授权未就绪；请在正常登录播放器中重新播放','file_saved':'已有保存记录，须独立校验本地文件后才能离线分析','source_not_registered':'来源未登记'}.get(stage,'组件处理中，尚未通过独立文件校验')}
    except (ValueError,KeyError,TypeError,OSError,AttributeError):
        return {'state':'invalid_receipt','component_online':online(),'capture_observed':False,'file_saved':False,'full_decode':False,'semantic_review':False,'qualified_gt':False,'reason':'组件脱敏状态无效或来源绑定不匹配，不接入文件'}

def sha_file(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    return h.hexdigest()

def full_probe(path,expected_duration=None):
    from .video_research import media_python
    script="""import importlib.util,json,sys
spec=importlib.util.spec_from_file_location('chartplayers_component',sys.argv[1]);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
r=m.probe(sys.argv[2],expected_duration=json.loads(sys.argv[3]));print(json.dumps(r,allow_nan=False))
"""
    if not COMPONENT.is_file():raise ValueError('下载组件完整性校验程序未安装')
    try:r=subprocess.run([media_python(),'-c',script,str(COMPONENT),str(path),json.dumps(expected_duration)],capture_output=True,text=True,timeout=3600)
    except (OSError,subprocess.TimeoutExpired):raise ValueError('全轨解码未完成，文件不得进入分析')
    if r.returncode:raise ValueError('本地文件全轨解码失败；未通过完整性校验')
    try:info=json.loads(r.stdout)
    except ValueError:raise ValueError('完整性校验输出无效')
    if info.get('media_validation_version')!='full-decode-v2' or info.get('full_media_decode_verified') is not True or info.get('complete_media_qualified') is not True:
        raise ValueError('全轨解码或时间覆盖未通过；文件保留，不进入分析')
    return info

# Registration only sends the canonical page identity. Media/auth data stay out
# of requests and public receipts. The companion's local key is memory-only.
def endpoint():
    value=os.environ.get('ZQ_CHARTPLAYERS_PORT','8793')
    try:port=int(value)
    except ValueError:raise ValueError('下载组件端口配置无效')
    if not 1024<=port<=65535:raise ValueError('下载组件端口配置无效')
    return 'http://127.0.0.1:'+str(port)

def local_key():
    value=os.environ.get('ZQ_CHARTPLAYERS_LOCAL_KEY')
    if value:return value
    path=Path(os.environ.get('ZQ_CHARTPLAYERS_KEY_FILE',COMPONENT.parent/'extension/config.js'))
    try:
        if not path.is_file() or path.stat().st_mode & 0o077 or path.stat().st_size>8192:return None
        match=re.search(r'const\s+LOCAL_KEY\s*=\s*("[^"\n]+")\s*;',path.read_text())
        return json.loads(match.group(1)) if match else None
    except (ValueError,OSError):return None

def _local_request(method,path,key,body=None):
    import requests
    with requests.Session() as session:
        session.trust_env=False
        with session.request(method,endpoint()+path,headers={'X-Local-Key':key},json=body,timeout=(1,5),allow_redirects=False,stream=True) as response:
            status=response.status_code
            if status not in (200,201):return status,None
            raw=bytearray()
            for block in response.iter_content(16384):
                raw.extend(block)
                if len(raw)>256*1024:raise ValueError('组件响应超过限制')
            return status,json.loads(raw)

def register_source(page_url,kind,date=None):
    """Explicit user submission, never called by polling/analysis workers."""
    import requests
    bound=identity(page_url)
    if bound is None or kind not in ('course_video','weekly_video','daily_video'):raise ValueError('登记来源无效')
    if date is not None:
        from datetime import date as Date
        try:
            if not isinstance(date,str) or not re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}',date):raise ValueError()
            Date.fromisoformat(date)
        except (ValueError,TypeError):raise ValueError('来源日期须为YYYY-MM-DD')
    base={'registered':False,'capture_observed':False,'file_saved':False,'full_decode':False,'semantic_review':False,'qualified_gt':False}
    def failure(state,reason,http=None):return {**base,'state':state,'reason':reason,'http_status':http}
    key=local_key()
    if not key:return failure('registration_auth_unready','本机组件连接凭据未就绪；用户任务已保存，请完成本地组件配置')
    try:
        status,payload=_local_request('GET','/queue',key)
        cap=payload.get('capabilities') if isinstance(payload,dict) else None
        if status in (401,403):return failure('registration_auth_unready','本机组件认证未就绪；用户任务已保留',status)
        if status==404:return failure('component_unsupported','运行中的旧组件没有来源登记能力；任务已保存，尚未在组件登记',status)
        if status!=200:return failure('registration_failed','组件能力检测失败，未发送登记请求',status)
        if not isinstance(cap,dict):return failure('component_unsupported','运行中的旧组件未声明来源登记能力；任务已保存，未发送登记请求',status)
        if cap.get('registration_api_version')!='sources-register-v1' or cap.get('source_registration') is not True or cap.get('registration_endpoint')!='/sources/register' or cap.get('registration_requires_local_key') is not True or cap.get('registration_auto_capture') is not False or cap.get('registration_auto_download') is not False or cap.get('registered_sources_require_manual_capture') is not True:return failure('component_unsupported','组件来源登记协议版本不受支持，未发送登记请求')
        if kind not in cap.get('supported_source_kinds',[]):return failure('component_unsupported','组件当前仅接受周会或每日扫描来源，未发送登记请求')
        body={'page_url':bound[1],'source_kind':kind}
        if date is not None:body['date']=date
        status,result=_local_request('POST','/sources/register',key,body)
        if status in (401,403):return failure('registration_auth_unready','本机组件认证未就绪；用户任务已保留',status)
        if status==404:return failure('component_unsupported','运行组件未提供来源登记接口；HTTP404不算登记成功',status)
        if status==409:return failure('registration_conflict','组件已有此来源但类型或日期冲突，请核对',status)
        if status not in (200,201) or not isinstance(result,dict):return failure('registration_failed','组件未接受登记；用户任务已保留，可手动重试',status)
        source=result.get('source')
        required={'video_id','page_url','source_kind','date','queue_order','status','manual_capture_required'}
        if not isinstance(source,dict) or not required<=set(source) or type(result.get('created')) is not bool or type(result.get('date_updated')) is not bool or type(source.get('queue_order')) is not int or source['queue_order']<0:
            return failure('registration_failed','组件登记响应字段类型或必需字段无效；用户任务已保留')
        returned_date=source['date']
        if returned_date is not None:
            from datetime import date as Date
            if not isinstance(returned_date,str) or not re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}',returned_date):return failure('registration_failed','组件登记响应日期无效；用户任务已保留')
            try:Date.fromisoformat(returned_date)
            except ValueError:return failure('registration_failed','组件登记响应日期无效；用户任务已保留')
        if source.get('video_id')!=bound[0] or source.get('page_url')!=bound[1] or source.get('source_kind')!=kind or source.get('status') not in ('pending_capture','queued','downloading','downloaded','downloaded_unverified','blocked','failed') or result.get('source_id')!=kind+':'+bound[0] or result.get('automatic_capture_started') is not False or result.get('automatic_download_started') is not False or (date is not None and source.get('date')!=date) or (result.get('created') is True and source.get('manual_capture_required') is not True):return failure('registration_failed','组件登记响应的身份或待采集状态不匹配')
        return {**base,'state':'awaiting_capture','registered':True,'source_id':bound[0],'canonical_page_url':bound[1],'source_kind':kind,'date':source.get('date'),'registration_version':'sources-register-v1','registration_http_status':status,'remote_source_id':result['source_id'],'source_status':source['status'],'created':result.get('created') is True,'date_updated':result.get('date_updated') is True,'queue_order':source['queue_order'],'automatic_capture_started':False,'automatic_download_started':False,'manual_capture_required':source.get('manual_capture_required'),'registered_sources_require_manual_capture':True,'reason':'来源已在本地组件登记；请通过已授权播放器正常播放，不自动下载'}
    except requests.RequestException:return failure('component_offline','下载组件不可连接或响应超时；用户任务已保存，可手动重试登记')
    except (ValueError,TypeError,KeyError):return failure('registration_failed','组件能力或登记响应无效；用户任务已保存')
