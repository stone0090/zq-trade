"""One local request, immutable wire receipts; never retries or repairs output."""
import hashlib
import json
import socket
import threading
import time
from urllib.parse import urlsplit
from pathlib import Path
import requests
from urllib3.util import Timeout as HTTPTimeout
from web.services.video_transport import receive_json, receive_sse
from web.services.scan_evidence import write_json

DEFAULTS = {'scan_model_max_tokens':8192, 'scan_model_read_timeout_seconds':1200,
            'scan_model_request_deadline_seconds':1800,
            'scan_model_transport_protocol':'json_v1'}

def parameters(settings):
    from web.services.runtime_settings import validate
    result={key:settings.get(key,default) for key,default in DEFAULTS.items()}
    for key,value in result.items():validate(key,str(value))
    for key in DEFAULTS:
        if key!='scan_model_transport_protocol':result[key]=int(result[key])
    return result

def strict_json(text):
    def pairs(items):
        result={}
        for key,value in items:
            if key in result:raise ValueError('duplicate JSON key')
            result[key]=value
        return result
    def constant(value):raise ValueError('nonfinite JSON constant')
    # json.loads accepts surrounding whitespace, but never fences/prose/repairs.
    return json.loads(text,object_pairs_hook=pairs,parse_constant=constant)

def admission_status(telemetry):
    if not isinstance(telemetry,dict):return False,None,None
    summary=telemetry.get('summary');server=telemetry.get('server')
    summary=summary if isinstance(summary,dict) else {}
    server=server if isinstance(server,dict) else {}
    active=summary.get('in_flight');queue=server.get('request_queue_depth',summary.get('queue_depth'))
    return type(active) is int and active==0 and type(queue) is int and queue==0,active,queue

def _receive_once(url,payload,directory,cfg):
    """Uses the video wire receivers; deadline also interrupts idle body reads.

    Closing the client's socket is not cancellation acknowledgement from the
    server. Any incomplete receipt therefore keeps unknown_remote_completion.
    """
    out=Path(directory);started=time.monotonic();deadline=started+cfg['scan_model_request_deadline_seconds']
    remote='not_submitted';error=None;answer=None;response=None;timer=None
    summary={'protocol':cfg['scan_model_transport_protocol'],'automatic_replay':False,
             'finish_reason':None,'usage':None,'model_called':False}
    expired=threading.Event()
    try:
        with requests.Session() as session:
            session.trust_env=False
            origin=urlsplit(url)
            # Other consumers (including video jobs) do not yet use the scan
            # lease. Fail closed on busy/unavailable service telemetry.
            metrics=session.get(f'{origin.scheme}://{origin.netloc}/metrics',
                timeout=HTTPTimeout(total=min(3,cfg['scan_model_request_deadline_seconds']),
                                    connect=min(3,cfg['scan_model_request_deadline_seconds'])),allow_redirects=False)
            try:
                telemetry=metrics.json() if metrics.status_code==200 else {}
            finally:metrics.close()
            idle,active,queue=admission_status(telemetry)
            write_json(out/'service-admission.json',{'idle_observed':idle,'in_flight':active,
                'queue_depth':queue,'atomic_cross_consumer_admission':False})
            if not idle:raise ValueError('shared model busy or telemetry unavailable')
            remaining=deadline-time.monotonic()
            if remaining<=0:raise TimeoutError('deadline before model submission')
            remote='unknown_remote_completion';summary['model_called']=True
            response=session.post(url,json=payload,stream=True,allow_redirects=False,
                headers={'X-Client-Request-ID':out.name},
                timeout=HTTPTimeout(total=remaining,connect=min(10,remaining),
                                    read=min(cfg['scan_model_read_timeout_seconds'],remaining)))
            write_json(out/'http.json',{'status':response.status_code,'url':url,
                'protocol':summary['protocol'],'elapsed_until_headers_seconds':time.monotonic()-started})
            def interrupt():
                expired.set()
                # urllib3 may release _connection on headers; buffered response
                # still retains the socket until the wire body is consumed.
                try:response.raw._fp.fp.raw._sock.shutdown(socket.SHUT_RDWR)
                except (AttributeError,OSError):pass
            remaining=deadline-time.monotonic()
            if remaining<=0:raise TimeoutError('request deadline before body reception')
            timer=threading.Timer(remaining,interrupt);timer.daemon=True;timer.start()
            raw=None
            try:
                if payload['stream'] and 200<=response.status_code<300:
                    raw=receive_sse(response,out,deadline)
                else:raw=receive_json(response,out,deadline)
            finally:
                if timer:timer.cancel()
            if expired.is_set() or time.monotonic()>deadline:raise TimeoutError('request deadline exceeded')
            if not 200<=response.status_code<300:
                remote='http_error_response';raise ValueError('model HTTP status '+str(response.status_code))
            remote='http_response_received'
            if not isinstance(raw,dict):raise ValueError('model response is not an object')
            write_json(out/'response.json',raw)
            choices=raw.get('choices');summary['usage']=raw.get('usage')
            if not isinstance(choices,list) or len(choices)!=1 or not isinstance(choices[0],dict):
                raise ValueError('exactly one model choice required')
            choice=choices[0];finish=choice.get('finish_reason');summary['finish_reason']=finish
            if finish in ('stop','length','content_filter'):remote='server_finished'
            message=choice.get('message')
            if isinstance(message,dict):
                for channel in ('content','reasoning_content','reasoning'):
                    value=message.get(channel)
                    if isinstance(value,str):(out/('response-'+channel+'.txt')).write_text(value,encoding='utf-8')
            if finish!='stop':raise ValueError('model did not finish with stop: '+str(finish))
            content=message.get('content') if isinstance(message,dict) else None
            if not isinstance(content,str):raise ValueError('model content is not text')
            candidate=strict_json(content)
            from web.services.scan_joint_m29.schema import errors as schema_errors
            schema=json.loads((Path(__file__).parent/'scan_joint_m29/model_output.schema.json').read_text())
            if schema_errors(candidate,schema):raise ValueError('model output schema mismatch')
            answer=candidate
    except Exception as exc:
        # Invalid complete JSON is not a timeout. Partial bytes/read timeout or
        # incomplete SSE cannot prove remote termination; no automatic replay.
        error='model_response_failure:'+type(exc).__name__
        if remote=='unknown_remote_completion' and (out/'http-body.json').exists() and json.loads((out/'http-body.json').read_text()).get('state')=='complete':
            remote='http_response_received'
        if (out/'transmission.json').exists():
            transmission=json.loads((out/'transmission.json').read_text())
            summary.update(finish_reason=transmission.get('finish_reason'),usage=transmission.get('usage'))
            if transmission.get('done') and summary['finish_reason'] in ('stop','length','content_filter'):
                remote='server_finished'
        if response is not None and not 200<=response.status_code<300:remote='http_error_response'
        summary['error_type']=type(exc).__name__
        write_json(out/'failure.json',{'error':error,'remote_completion_state':remote,
            'automatic_replay':False,'notification_eligible':False})
    finally:
        if timer:timer.cancel()
        if response is not None:response.close()
        summary.update(remote_completion_state=remote,elapsed_seconds=time.monotonic()-started,
                       deadline_exceeded=expired.is_set(),output_schema_valid=answer is not None)
        for name in ('response.raw','response-sse.raw'):
            if (out/name).exists():summary[name]={'bytes':(out/name).stat().st_size,'sha256':hashlib.sha256((out/name).read_bytes()).hexdigest()}
        write_json(out/'remote-completion.json',summary)
    return answer,error

def request_once(url,payload,directory,cfg):
    from web.services.scan_model_gate import reserve,Blocked
    out=Path(directory)
    try:
        with reserve(url,payload,out):return _receive_once(url,payload,out,cfg)
    except Blocked as exc:
        error='model_request_blocked:'+exc.code
        write_json(out/'failure.json',{'error':error,'automatic_replay':False,
                   'notification_eligible':False,'model_called':False})
        write_json(out/'remote-completion.json',{'model_called':False,'automatic_replay':False,
                   'remote_completion_state':'not_submitted','blocked_by':exc.code})
        return None,error
