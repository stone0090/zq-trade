"""Acquisition-only adapter for existing companion and VideoStore; no media fetcher."""
import json
import uuid
import re
from pathlib import Path
from . import chartplayers_bridge as bridge

def source_date(value):
    """Source display dates are not decision cutoffs; preserve raw time and zone gaps."""
    from datetime import date,datetime
    if value is None:return {'date':None,'source_time_raw':None,'source_time_zone':'unknown'}
    if not isinstance(value,str):raise ValueError('来源日期无效')
    if re.fullmatch(r'\d{4}-\d{2}-\d{2}',value):
        return {'date':date.fromisoformat(value).isoformat(),'source_time_raw':value,'source_time_zone':'unknown'}
    if not re.fullmatch(r'\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}(?::\d{2}(?:\.\d{1,6})?)?(?:Z|[+-]\d{2}:\d{2})?',value):raise ValueError('来源日期格式无效')
    parsed=datetime.fromisoformat(value.replace('Z','+00:00'))
    return {'date':parsed.date().isoformat(),'source_time_raw':value,
            'source_time_zone':str(parsed.utcoffset()) if parsed.tzinfo else 'unknown'}

def catalog():
    path=bridge.root()/'download-state.json'
    result={'items':[],'download_root':str(bridge.root()),'component_online':bridge.online(),
            'automatic_download_started':False,'source_completeness_verified':False}
    if not path.is_file():return {**result,'error':'组件尚未保存队列状态'}
    try:
        if path.stat().st_size>16*1024**2:raise ValueError()
        rows=json.loads(path.read_text())['rows'];seen=set()
        if not isinstance(rows,list) or len(rows)>10000:raise ValueError()
        for row in rows:
            bound=bridge.identity(row.get('page_url',''))
            if not bound or bound[0]!=row.get('video_id') or row.get('source_kind') not in ('weekly_video','daily_video','course_video') or bound[0] in seen:raise ValueError()
            seen.add(bound[0]);kind=row['source_kind'];vid=bound[0]
            status=row.get('status')
            if status not in ('pending_capture','queued','downloading','downloaded','downloaded_unverified','blocked','failed'):status='unknown'
            try:date_fields=source_date(row.get('date'))
            except ValueError:date_fields={'date':None,'source_time_raw':None,'source_time_zone':'unknown','source_date_issue':'组件原始日期格式无效；原状态文件保留，未推算日期'}
            reported=bool(row.get('path') and row.get('sha256'))
            result['items'].append({'source_id':vid,'page_url':bound[1],'source_kind':kind,**date_fields,
                'status':status,'queue_order':row.get('queue_order') if type(row.get('queue_order')) is int else None,
                'download_directory':str(bridge.root()/kind/vid),'file_saved_reported':reported,
                'full_decode_reported':row.get('full_media_decode_verified') is True,
                'source_completeness_verified':False,'qualified_gt':False,
                'response_diagnostics':bridge.safe_diagnostics(row.get('last_response_diagnostics')),
                'reason':('响应HTTP200但不是标准HLS，媒体协议尚未支持；不自动重试' if status=='blocked' and (row.get('last_response_diagnostics') or {}).get('http_status')==200 and (row.get('last_response_diagnostics') or {}).get('standard_hls_header') is False else {'blocked':'媒体保存受阻；不自动重试','failed':'媒体保存失败；不自动重试','pending_capture':'等待已授权播放器采集','downloaded':'组件报告保存并校验，仍需Web独立文件校验','downloaded_unverified':'组件报告文件已保存，但完整性未通过'}.get(status,'组件状态仅供观察，不代表下载完成'))})
    except (ValueError,KeyError,TypeError,OSError,AttributeError):return {**result,'items':[],'error':'组件队列格式或来源绑定无效'}
    return result

def mirror_selected(store,source_ids):
    """Copy selected existing source identities locally; never re-register or recapture."""
    if not source_ids or len(source_ids)>50:raise ValueError('请选择1至50条已有来源')
    data=catalog()
    if data.get('error'):raise ValueError(data['error'])
    indexed={r['source_id']:r for r in data['items']}
    chosen=[indexed[x] for x in dict.fromkeys(source_ids) if x in indexed]
    if len(chosen)!=len(set(source_ids)):raise ValueError('所选来源不在当前组件队列')
    root=store.settings()['root'];ids=[]
    # Snapshot before transaction; this only reads local state, no HTTP download.
    receipts={r['source_id']:{**bridge.snapshot(r['source_id'],r['page_url'],r['source_kind']),
        'date':r['date'],'source_date':r['date'],'source_time_raw':r['source_time_raw'],'source_time_zone':r['source_time_zone']} for r in chosen}
    with store.connect() as c:
        for row in chosen:
            old=c.execute('SELECT * FROM videos WHERE source_url=?',(row['page_url'],)).fetchone()
            if old and old['source_kind']!=row['source_kind']:raise ValueError('现有Web来源类型冲突')
            ident=old['id'] if old else uuid.uuid4().hex;receipt=receipts[row['source_id']]
            if not old:c.execute('INSERT INTO videos(id,source_url,source_kind,stage,error,root) VALUES(?,?,?,?,?,?)',
                (ident,row['page_url'],row['source_kind'],receipt['state'],receipt['reason'],root))
            c.execute('INSERT OR IGNORE INTO chartplayers_sources VALUES(?,?,?)',
                (ident,row['source_id'],json.dumps(receipt,ensure_ascii=False)))
            ids.append(ident)
    return [store.get(ident) for ident in ids]

def managed_path(store,row):
    """Existing imports deduplicate bytes across source rows; validate the owning row."""
    path=Path(row.get('path') or '').resolve()
    if not path.is_file():raise ValueError('受管文件缺失')
    with store.connect() as c:
        owners=c.execute('SELECT id,root FROM videos WHERE path=? AND sha256=?',(row['path'],row['sha256'])).fetchall()
    if not any(path.is_relative_to((Path(owner['root'])/owner['id']).resolve()) for owner in owners):
        raise ValueError('受管文件路径无效，未找到同指纹的受管所有者')
    return path

def reusable_blob(store,path,digest):
    """Only reuse a registered final file whose bytes still match the new import."""
    try:
        target=managed_path(store,{'path':str(path),'sha256':digest})
        before=target.stat()
        if target.name.endswith(('.partial','.part')) or not 0<before.st_size<=8*1024**3:return False
        actual=bridge.sha_file(target);after=target.stat()
        fields=('st_dev','st_ino','st_size','st_mtime_ns','st_ctime_ns')
        return actual==digest and all(getattr(before,k)==getattr(after,k) for k in fields)
    except (OSError,ValueError):return False

def local_validation(store,ident):
    """Explicit offline full decode of imported media; append receipt, preserve original."""
    row=store.get(ident)
    if row.get('chartplayers'):raise ValueError('ChartPlayers文件须使用已有组件独立校验流程')
    if not row.get('local_source') or row['stage'] not in ('indexed','analyzed'):raise ValueError('本地文件尚未索引')
    path=managed_path(store,row)
    digest=bridge.sha_file(path)
    if digest!=row['sha256']:raise ValueError('受管文件指纹不匹配')
    report=bridge.full_probe(path)
    if bridge.sha_file(path)!=digest:raise ValueError('校验期间文件变化')
    receipt={'file_sha256':digest,'file_bytes':path.stat().st_size,'path':str(path),'full_decode':True,
             'report':report,'source_completeness_verified':False,'qualified_gt':False}
    with store.connect() as c:
        c.execute('CREATE TABLE IF NOT EXISTS acquisition_validations(id TEXT PRIMARY KEY,video_id TEXT NOT NULL,receipt_json TEXT NOT NULL,created TEXT DEFAULT CURRENT_TIMESTAMP)')
        c.executescript("CREATE TRIGGER IF NOT EXISTS acquisition_validation_no_update BEFORE UPDATE ON acquisition_validations BEGIN SELECT RAISE(ABORT,'immutable validation'); END; CREATE TRIGGER IF NOT EXISTS acquisition_validation_no_delete BEFORE DELETE ON acquisition_validations BEGIN SELECT RAISE(ABORT,'immutable validation'); END;")
        c.execute('INSERT INTO acquisition_validations(id,video_id,receipt_json) VALUES(?,?,?)',(uuid.uuid4().hex,ident,json.dumps(receipt)))
    return receipt

def readback(store,ident):
    row=store.get(ident);path=managed_path(store,row)
    if row.get('chartplayers'):
        store.ensure_chartplayers_ready(row)
        if row['chartplayers'].get('full_decode') is not True:raise ValueError('尚未完成独立全轨解码')
    else:
        with store.connect() as c:
            exists=c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='acquisition_validations'").fetchone()
            receipt=c.execute('SELECT receipt_json FROM acquisition_validations WHERE video_id=? ORDER BY rowid DESC LIMIT 1',(ident,)).fetchone() if exists else None
        if not receipt:raise ValueError('本地文件仅已索引，尚未独立全轨解码')
        receipt=json.loads(receipt[0])
        if receipt.get('file_sha256')!=row['sha256'] or receipt.get('path')!=str(path) or not receipt.get('full_decode'):raise ValueError('本地校验记录不匹配')
    if bridge.sha_file(path)!=row['sha256']:raise ValueError('文件已变化，不允许回读')
    return path

def recording_links(store):
    with store.connect() as c:
        exists=c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='acquisition_source_links'").fetchone()
        return [json.loads(r[0]) for r in c.execute('SELECT receipt_json FROM acquisition_source_links ORDER BY rowid DESC')] if exists else []

def associate_recording(store,manifest_path):
    """Explicit mapping of already indexed, closed recording fragments; never import/copy."""
    import hashlib,math
    path=Path(manifest_path).expanduser()
    if not path.is_absolute() or not path.is_file() or path.stat().st_size>1024**2:raise ValueError('请输入不超过1MiB的本地来源关联清单绝对路径')
    raw=path.read_bytes();data=json.loads(raw)
    if not isinstance(data,dict):raise ValueError('来源关联清单须为对象')
    bound=bridge.identity(data.get('source_url',''))
    if data.get('format')!='recording-source-v1' or not bound or data.get('acquisition_method')!='authorized_obs_recording' or data.get('source_kind') not in ('weekly_video','daily_video','course_video'):
        raise ValueError('来源关联格式、页面身份或授权录屏方式无效')
    fragments=data.get('fragments')
    if not isinstance(fragments,list) or not 1<=len(fragments)<=50:raise ValueError('需要1至50份已封存并索引的录屏片段')
    accepted=[];seen=set()
    for item in fragments:
        if not isinstance(item,dict) or not isinstance(item.get('web_video_id'),str):raise ValueError('片段身份无效')
        row=store.get(item['web_video_id'])
        if row['id'] in seen or not row.get('local_source') or row.get('chartplayers') or row['source_kind']!=data['source_kind'] or row['stage'] not in ('indexed','analyzed') or item.get('recording_closed') is not True:
            raise ValueError('片段须为已封存、已索引且来源类型一致的本地文件；不接入录制中或重复片段')
        seen.add(row['id']);managed=managed_path(store,row)
        if bridge.sha_file(managed)!=row['sha256'] or item.get('file_sha256')!=row['sha256']:raise ValueError('片段指纹或受管文件路径不匹配')
        speed=item.get('declared_playback_speed')
        if speed is not None and (type(speed) not in (int,float) or not math.isfinite(speed) or speed<=0):raise ValueError('声明播放倍速须为正数或未知')
        mappings=item.get('time_mapping',[])
        if not isinstance(mappings,list) or len(mappings)>2000:raise ValueError('时间映射须为有界列表；未知时显式填空')
        clean=[]
        for mapping in mappings:
            if not isinstance(mapping,dict):raise ValueError('时间映射项须为对象')
            keys=('record_start_seconds','record_end_seconds','source_start_seconds','source_end_seconds','playback_speed')
            if any(type(mapping.get(k)) not in (int,float) or not math.isfinite(mapping[k]) for k in keys):raise ValueError('每段映射须明确记录时间、原始时间与播放倍速')
            if mapping['record_start_seconds']<0 or mapping['source_start_seconds']<0 or mapping['record_end_seconds']<=mapping['record_start_seconds'] or mapping['source_end_seconds']<=mapping['source_start_seconds'] or mapping['playback_speed']<=0:raise ValueError('时间映射范围或倍速无效')
            if mapping['record_end_seconds']>row['duration']+.25:raise ValueError('映射超出已索引录屏范围')
            clean.append({k:mapping[k] for k in keys})
        accepted.append({'web_video_id':row['id'],'file_sha256':row['sha256'],'recording_closed_declared':True,
            'declared_playback_speed':speed,'playback_speed_verified':False,'time_mapping':clean,'mapping_state':'manual_unverified' if clean else 'unknown','source_zero_equals_record_zero':False})
    receipt={'id':uuid.uuid4().hex,'source_id':bound[0],'source_url':bound[1],'source_kind':data['source_kind'],
        'acquisition_method':'authorized_obs_recording','fragments':accepted,'manifest_sha256':hashlib.sha256(raw).hexdigest(),
        'source_coverage_state':'unknown','source_completeness_verified':False,'qualified_gt':False,
        'note':'时间映射为人工声明，未核；不推断record0=source0，主片与补片未自动拼成完整课程'}
    with store.connect() as c:
        c.executescript("CREATE TABLE IF NOT EXISTS acquisition_source_links(id TEXT PRIMARY KEY,receipt_json TEXT NOT NULL,created TEXT DEFAULT CURRENT_TIMESTAMP); CREATE TRIGGER IF NOT EXISTS acquisition_source_no_update BEFORE UPDATE ON acquisition_source_links BEGIN SELECT RAISE(ABORT,'immutable source link'); END; CREATE TRIGGER IF NOT EXISTS acquisition_source_no_delete BEFORE DELETE ON acquisition_source_links BEGIN SELECT RAISE(ABORT,'immutable source link'); END;")
        c.execute('INSERT INTO acquisition_source_links(id,receipt_json) VALUES(?,?)',(receipt['id'],json.dumps(receipt)))
    return receipt
