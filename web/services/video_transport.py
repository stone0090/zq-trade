"""Versioned HTTP receipts. Raw SSE survives partial, timeout and invalid JSON."""
import base64,hashlib,json,time
from pathlib import Path


def capacity_hint(cfg):
    # Explicit planning example, never measured throughput or a completion guarantee.
    seconds=120+cfg['max_tokens']/8
    return {'assumed_prefill_seconds':120,'assumed_decode_tokens_per_second':8,'estimated_upper_budget_seconds':seconds,'read_timeout_seconds':cfg['read_timeout_seconds'],'request_deadline_seconds':cfg.get('request_deadline_seconds',1800),'transport_protocol':cfg.get('transport_protocol','json_v1'),'warning':'估算仅供配置参考；900秒无法保证8192 token完成。流式读取超时是无数据等待上限，总请求期限另行限制，服务可能在客户端离开后继续运行。','read_budget_may_be_insufficient':cfg.get('transport_protocol','json_v1')=='json_v1' and cfg['read_timeout_seconds']<seconds}


def receive_sse(response,out,deadline):
    """Persist exact bytes and complete raw events; only [DONE]+stop permits parsing."""
    out=Path(out);summary={'protocol':'openai_sse_v1','state':'partial','done':False,'finish_reason':None,'usage':None,'events':0,'raw_bytes':0,'content_chars':0,'reasoning_channel_chars':{},'automatic_replay':False};content=[];channels={};pending=bytearray();null_content=False
    def receipt():
        summary['content_chars']=sum(len(x) for x in content);summary['reasoning_channel_chars']={k:sum(len(x) for x in v) for k,v in channels.items()}
        temporary=out/'.transmission.tmp';temporary.write_text(json.dumps(summary,ensure_ascii=False,indent=2));temporary.replace(out/'transmission.json')
    receipt()
    try:
        with (out/'response-sse.raw').open('wb') as raw,(out/'response-sse-events.jsonl').open('a') as journal:
            for chunk in response.iter_content(chunk_size=1):
                if not chunk:continue
                raw.write(chunk);pending.extend(chunk);summary['raw_bytes']+=len(chunk)
                if time.monotonic()>deadline:raise TimeoutError('总请求期限已到，原SSE保留，服务端完成未知')
                if not(pending.endswith(b'\n\n') or pending.endswith(b'\r\n\r\n')):continue
                event=bytes(pending);pending.clear();raw.flush()
                summary['events']+=1;journal.write(json.dumps({'index':summary['events'],'byte_end':summary['raw_bytes'],'raw_event_base64':base64.b64encode(event).decode(),'sha256':hashlib.sha256(event).hexdigest()},ensure_ascii=False)+'\n');journal.flush()
                values=[line[5:].lstrip(b' ') for line in event.splitlines() if line.startswith(b'data:')]
                if not values:receipt();continue
                data=b'\n'.join(values).decode('utf-8')
                if data=='[DONE]':summary['done']=True;receipt();break
                body=json.loads(data)
                if not isinstance(body,dict) or body.get('error'):raise ValueError('SSE事件包含错误或非法对象')
                if body.get('usage') is not None:summary['usage']=body['usage']
                for choice in body.get('choices',[]):
                    if summary['finish_reason'] is not None:raise ValueError('SSE终态后再次出现候选事件或冲突终态；不能覆盖首次finish_reason')
                    if choice.get('index',0)!=0:raise ValueError('只支持单候选SSE输出')
                    if choice.get('finish_reason') is not None:summary['finish_reason']=choice['finish_reason']
                    delta=choice.get('delta',{})
                    for key in ('content','reasoning_content','reasoning'):
                        value=delta.get(key)
                        if key=='content' and key in delta and value is None:null_content=True
                        if value is None:continue
                        if not isinstance(value,str):raise ValueError('SSE文本通道不是字符串')
                        if key=='content':content.append(value)
                        else:channels.setdefault(key,[]).append(value)
                        with (out/('stream-channel-'+key+'.txt')).open('ab') as channel:channel.write(value.encode('utf-8'));channel.flush()
                receipt()
            raw.flush()
        if not summary['done']:raise ValueError('SSE断流或EOF，缺少[DONE]；保留partial，服务完成未知')
        summary['state']='complete';receipt()
        text=''.join(content) if content else None
        msg={'content':text,**{k:''.join(v) for k,v in channels.items()}}
        assembled={'choices':[{'message':msg,'finish_reason':summary['finish_reason']}],'usage':summary['usage'] or {}}
        (out/'response-assembled.json').write_text(json.dumps(assembled,ensure_ascii=False,indent=2))
        return assembled
    except Exception as exc:
        summary.update(state='partial',error=type(exc).__name__+': '+str(exc));receipt();raise


def receive_json(response,out,deadline):
    """JSON wire protocol; incremental client persistence and finite body reception."""
    out=Path(out);receipt={'protocol':'openai-json-v1','state':'partial','body_bytes':0,'automatic_replay':False};chunks=[]
    def save():
        tmp=out/'.http-body.tmp';tmp.write_text(json.dumps(receipt,indent=2));tmp.replace(out/'http-body.json')
    save()
    try:
        with (out/'response.raw').open('wb') as raw:
            for chunk in response.iter_content(chunk_size=1):
                if not chunk:continue
                raw.write(chunk);chunks.append(chunk);receipt['body_bytes']+=len(chunk)
                if time.monotonic()>deadline:raise TimeoutError('总请求期限已到，原JSON字节保留，服务端完成未知')
                if receipt['body_bytes']%4096==0:raw.flush();save()
            raw.flush()
        receipt['state']='complete';save()
    except Exception as exc:
        receipt['error']=type(exc).__name__+': '+str(exc);save();raise
    return json.loads(b''.join(chunks))
