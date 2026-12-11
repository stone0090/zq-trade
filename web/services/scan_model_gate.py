"""Durable endpoint-wide scan exclusion, including unknown remote completions."""
import hashlib,json,os
from contextlib import contextmanager
from datetime import datetime,timezone
from pathlib import Path
from urllib.parse import urlsplit
from filelock import FileLock,Timeout
from web import config
from web.services.scan_joint_m29.contract import sha
from web.services.scan_evidence import write_json

class Blocked(Exception):
    def __init__(self,code):self.code=code;super().__init__(code)

def path_for(url):
    from web.services.vision_backend import validate_local_url
    u=urlsplit(validate_local_url(url))
    # Aliases and endpoint paths do not create separate gates on one local port.
    identity=f'{u.scheme}://loopback:{u.port or (443 if u.scheme=="https" else 80)}'
    root=Path(os.environ.get('ZQ_SCAN_MODEL_GATE_DIR',str(config.ROOT_DIR/'data/model-request-gates'))).resolve()
    root.mkdir(parents=True,exist_ok=True)
    return root/(hashlib.sha256(identity.encode()).hexdigest()+'.json')

def save(path,record):
    tmp=path.with_suffix('.tmp');tmp.write_text(json.dumps(record,ensure_ascii=False,indent=2));tmp.replace(path)

@contextmanager
def reserve(url,payload,out,*,consumer="scan",identity=None):
    path=path_for(url);lock=FileLock(str(path)+'.lock')
    try:lock.acquire(timeout=0)
    except Timeout:raise Blocked('endpoint_busy')
    try:
        old=json.loads(path.read_text()) if path.exists() else None
        if old and old.get('state') not in ('server_finished','http_error_response','confirmed_server_finished','not_submitted'):
            raise Blocked('unresolved_remote_request')
        public=identity if identity is not None else json.loads(payload['messages'][1]['content'][0]['text'])
        if consumer not in ('scan','video','prompt_debug') or any(not isinstance(public.get(k),str) or not public[k] for k in ('request_id','task_id','input_sha256')):
            raise ValueError('request identity required before reservation')
        if (out/'remote-completion.json').exists():raise ValueError('attempt artifact directory must be fresh')
        record={'consumer':consumer,'state':'unknown_remote_completion','request_id':public['request_id'],
                'task_id':public['task_id'],'input_sha256':public['input_sha256'],
                'request_sha256':sha(payload),'artifact_directory':str(out.resolve()),
                'started_utc':datetime.now(timezone.utc).isoformat(),'automatic_replay':False}
        # Reserve before sending: a client crash keeps the conservative lock.
        write_json(out/'request_identity.json',record);save(path,record)
        primary=None
        try:yield
        except BaseException as exc:
            primary=exc
            raise
        finally:
            try:
                summary_path=out/'remote-completion.json'
                if summary_path.exists():
                    summary=json.loads(summary_path.read_text())
                    state=summary.get('remote_completion_state',summary.get('state'))
                    record['state']='not_submitted' if state=='not_sent' else state
                    if record['state'] not in ('server_finished','http_error_response','not_submitted'):
                        record['state']='unknown_remote_completion'
                    record['finish_reason']=summary.get('finish_reason')
                save(path,record)
            except BaseException as cleanup:
                # The initial reservation remains unknown on disk if receipt/final-save fails.
                if primary is not None:primary.add_note('gate cleanup failed: '+type(cleanup).__name__+': '+str(cleanup))
                else:raise
    finally:
        import sys
        primary=sys.exc_info()[1]
        try:lock.release()
        except BaseException as cleanup:
            if primary is not None:primary.add_note('gate unlock failed: '+type(cleanup).__name__+': '+str(cleanup))
            else:raise

def confirm_finished(url,request_id,evidence_path):
    """Explicit reconciliation only; generic idle metrics are insufficient.

    The caller must provide an independently verified completion receipt bound
    to this exact request ID and request SHA. No automatic confirmation exists.
    """
    path=path_for(url)
    with FileLock(str(path)+'.lock',timeout=0):
        record=json.loads(path.read_text());evidence_path=Path(evidence_path)
        evidence=json.loads(evidence_path.read_text())
        if record['request_id']!=request_id or any(evidence.get(k)!=record[k] for k in ('request_id','request_sha256')):
            raise ValueError('completion evidence request binding mismatch')
        if evidence.get('remote_completion_state')!='server_finished' or not isinstance(evidence.get('confirmation_source'),str) or not evidence['confirmation_source'].strip():
            raise ValueError('explicit bound server completion evidence required')
        if record['state'] not in ('unknown_remote_completion','http_response_received'):
            raise ValueError('request is not awaiting explicit reconciliation')
        record.update(state='confirmed_server_finished',confirmation={'path':str(evidence_path.resolve()),
            'sha256':hashlib.sha256(evidence_path.read_bytes()).hexdigest(),'confirmed_utc':datetime.now(timezone.utc).isoformat()})
        save(path,record)
