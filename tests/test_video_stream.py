"""Actual loopback HTTP/SSE fakes only; never contacts a model server."""
import copy,json,os,shutil,threading,time
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
from tests import test_video_model as base,test_video_context as context


def event(body):return ('data: '+json.dumps(body,ensure_ascii=False)+'\r\n\r\n').encode()
def delta(content=None,reasoning=None,finish=None):
    d={}
    if content is not None:d['content']=content
    if reasoning is not None:d['reasoning_content']=reasoning
    return event({'choices':[{'index':0,'delta':d,'finish_reason':finish}]})
DONE=b'data: [DONE]\r\n\r\n'

@contextmanager
def http_fake(parts,json_response=False):
    state={'calls':0,'requests':[]}
    class Handler(BaseHTTPRequestHandler):
        protocol_version='HTTP/1.1'
        def log_message(self,*args):pass
        def handle(self):
            try:super().handle()
            except ConnectionResetError:pass
        def do_GET(self):
            body=json.dumps({'summary':{'in_flight':0,'requests_started':state['calls'],'requests_completed':state['calls']}}).encode();self.send_response(200);self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
        def do_POST(self):
            state['calls']+=1;state['requests'].append(json.loads(self.rfile.read(int(self.headers['Content-Length']))));self.send_response(200);self.send_header('Content-Type','application/json' if json_response else 'text/event-stream');self.send_header('Content-Length',str(sum(len(b) for _,b in parts)));self.end_headers();self.wfile.flush()
            try:
                for delay,data in parts:
                    if delay:time.sleep(delay)
                    self.wfile.write(data);self.wfile.flush()
            except (BrokenPipeError,ConnectionResetError):pass
    server=ThreadingHTTPServer(('127.0.0.1',0),Handler);t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
    try:yield 'http://127.0.0.1:'+str(server.server_port)+'/v1',state
    finally:server.shutdown();server.server_close();t.join()


def compact(proposal):
    p=copy.deepcopy(proposal);pool=[];lookup={}
    def ident(binding):
        pair=(binding['source_line'],binding['quote'])
        if pair not in lookup:
            lookup[pair]='e'+str(len(pool));pool.append({'id':lookup[pair],**binding})
        return lookup[pair]
    def convert(node):
        if isinstance(node,dict):
            if 'original_modality_quote' in node:
                q=node.pop('original_modality_quote');node['modality_evidence_ref']=next((ident(b) for b in node.get('quote_bindings',[]) if q and q in b['quote']),None)
            for a,b in [('quote_bindings','evidence_refs'),('background_quote_bindings','background_evidence_refs'),('stage_quote_bindings','stage_evidence_refs'),('source_quote_bindings','source_evidence_refs')]:
                if a in node:node[b]=[ident(v) for v in node.pop(a)]
            for v in list(node.values()):convert(v)
        elif isinstance(node,list):
            for v in node:convert(v)
    for group in ('valuable_views','gt_candidates','software_proposals'):
        for item in p[group]:
            item.pop('source_lines',None);item.pop('exact_source_quotes',None);convert(item)
    p['evidence']=pool;return p


class VideoStreamTests(TestCase):
    setUp=base.VideoModelTests.setUp
    proposal=base.VideoModelTests.proposal
    def run_http(self,parts,protocol='sse_v1',accelerated_read=None,deadline=None,version='v4'):
        with http_fake(parts,json_response=protocol=='json_v1') as (url,state),patch('web.services.video_model.frozen',return_value=False):
            self.q.configure({'execution_enabled':True,'base_url':url,'model_name':'engineering-http-fake-no-model','transport_protocol':protocol,'output_schema_version':version});self.q.execute(self.job['id'])
            cfg=self.q.settings()
            if accelerated_read is not None:cfg['read_timeout_seconds']=accelerated_read
            if deadline is not None:cfg['request_deadline_seconds']=deadline
            with patch.object(self.q,'settings',return_value=cfg):self.assertTrue(self.q.tick())
            self.assertEqual(state['calls'],1);result=self.q.artifacts(self.job['id']);result['fake_http_request']=state['requests'][0]
        capture=os.environ.get('P49_FAKE_RECEIPTS_DIR')
        if capture:
            dest=Path(capture)/self._testMethodName;dest.mkdir(parents=True,exist_ok=True);shutil.copytree(Path(result['job']['artifact_dir']),dest/'artifact',dirs_exist_ok=True);(dest/'job.json').write_text(json.dumps(result,ensure_ascii=False,indent=2))
        return result

    def test_stop_done_usage_split_utf8_real_http_persists_exact_events_and_channels(self):
        text=json.dumps(self.proposal(),ensure_ascii=False);wire=delta(reasoning='engineering fake reasoning')+delta(text[:40])+delta(text[40:],finish='stop')+event({'choices':[],'usage':{'prompt_tokens':20,'completion_tokens':10}})+DONE
        # Network write fragments split UTF8 and event delimiters; received byte stream exact.
        r=self.run_http([(0,wire[:37]),(.01,wire[37:84]),(0,wire[84:])]);out=Path(r['job']['artifact_dir']);self.assertEqual((out/'response-sse.raw').read_bytes(),wire);self.assertEqual(r['job']['status'],'completed_pending_review');self.assertEqual(r['transmission']['usage']['completion_tokens'],10);self.assertTrue(r['transmission']['done']);self.assertEqual((out/'stream-channel-content.txt').read_text(),text);self.assertTrue((out/'stream-channel-reasoning_content.txt').exists());self.assertEqual(len((out/'response-sse-events.jsonl').read_text().splitlines()),5)

    def test_eof_partial_retains_text_without_proposal_or_replay(self):
        wire=delta('{"valuable_views":')
        r=self.run_http([(0,wire)]);out=Path(r['job']['artifact_dir']);self.assertEqual(r['transmission']['state'],'partial');self.assertEqual(r['job']['remote_completion_state'],'unknown_remote_completion');self.assertFalse((out/'proposal.json').exists());self.assertEqual((out/'response-sse.raw').read_bytes(),wire)
        with patch('web.services.video_model.frozen',return_value=False):
            with self.assertRaises(ValueError):self.q.execute(self.job['id'])
            self.assertFalse(self.q.tick())

    def test_length_done_retains_raw_but_never_parses_partial_json(self):
        r=self.run_http([(0,delta('{',finish='length')+DONE)]);self.assertEqual(r['job']['status'],'failed');self.assertEqual(r['job']['remote_completion_state'],'server_finished');self.assertEqual(r['transmission']['finish_reason'],'length');self.assertNotIn('proposal',r)

    def test_null_content_with_reasoning_stop_does_not_invent_final_json(self):
        wire=event({'choices':[{'index':0,'delta':{'content':None,'reasoning_content':'fake-only'},'finish_reason':'stop'}]})+DONE
        r=self.run_http([(0,wire)]);self.assertEqual(r['job']['status'],'failed');self.assertEqual(r['transmission']['content_chars'],0);self.assertNotIn('proposal',r)

    def test_finish_without_done_stays_remote_unknown(self):
        r=self.run_http([(0,delta('{}',finish='stop'))]);self.assertEqual(r['transmission']['state'],'partial');self.assertEqual(r['job']['remote_completion_state'],'unknown_remote_completion');self.assertNotIn('proposal',r)

    def test_conflicting_terminal_never_overwrites_length(self):
        r=self.run_http([(0,delta('{',finish='length')+delta('}',finish='stop')+DONE)]);self.assertEqual(r['transmission']['finish_reason'],'length');self.assertEqual(r['transmission']['state'],'partial');self.assertNotIn('proposal',r)

    def test_new_content_after_terminal_is_preserved_and_rejected(self):
        wire=delta('{}',finish='stop')+delta('extra')+DONE;r=self.run_http([(0,wire)]);out=Path(r['job']['artifact_dir']);self.assertEqual(r['transmission']['state'],'partial');self.assertIn(b'extra',(out/'response-sse.raw').read_bytes());self.assertNotIn('proposal',r)

    def test_slow_real_http_timeout_retains_already_flushed_event(self):
        first=delta('{"partial":');r=self.run_http([(0,first),(.3,delta('true}',finish='stop')+DONE)],accelerated_read=.05);out=Path(r['job']['artifact_dir']);self.assertEqual((out/'response-sse.raw').read_bytes(),first);self.assertEqual(r['transmission']['events'],1);self.assertEqual(r['transmission']['state'],'partial');self.assertEqual(r['job']['remote_completion_state'],'unknown_remote_completion')

    def test_request_deadline_stops_continuous_stream_without_replay(self):
        r=self.run_http([(0,delta('{')),(.02,delta('x')),(.02,delta('y')),(.02,delta('}',finish='stop')+DONE)],deadline=.05);self.assertEqual(r['transmission']['state'],'partial');self.assertIn('期限',r['job']['error']);self.assertNotIn('proposal',r)

    def test_nonstream_real_http_remains_supported(self):
        body={'choices':[{'message':{'content':json.dumps(self.proposal())},'finish_reason':'stop'}],'usage':{'test_only':True}}
        r=self.run_http([(0,json.dumps(body).encode())],protocol='json_v1');self.assertEqual(r['job']['status'],'completed_pending_review');self.assertFalse(r['fake_http_request']['stream']);self.assertNotIn('transmission',r)

    def test_nonstream_slow_real_http_is_unknown_and_not_replayed(self):
        r=self.run_http([(.3,b'{}')],protocol='json_v1',accelerated_read=.05);self.assertEqual(r['job']['status'],'failed');self.assertEqual(r['job']['remote_completion_state'],'unknown_remote_completion');self.assertNotIn('proposal',r)

    def test_nonstream_deadline_bounds_continuous_body_progress(self):
        r=self.run_http([(0,b'{'),(.02,b' '),(.02,b' '),(.02,b'}')],protocol='json_v1',deadline=.05)
        self.assertEqual(r['job']['status'],'failed');self.assertIn('期限',r['job']['error']);self.assertEqual(r['http-body']['state'],'partial');self.assertNotIn('proposal',r)

    def test_configuration_capacity_and_protocol_version_bounds(self):
        for key,value in [('transport_protocol','unknown'),('output_schema_version','v9'),('request_deadline_seconds',0),('request_deadline_seconds',3601)]:
            with self.assertRaises(ValueError):self.q.configure({key:value})
        cfg=self.q.configure({'max_tokens':8192,'read_timeout_seconds':900});self.assertTrue(cfg['capacity_hint']['read_budget_may_be_insufficient'])
        cfg=self.q.configure({'transport_protocol':'sse_v1'});self.assertFalse(cfg['capacity_hint']['read_budget_may_be_insufficient'])

    def test_v5_stream_real_http_preserves_raw_and_derived_review_separately(self):
        proposal=compact(self.proposal());text=json.dumps(proposal,ensure_ascii=False)
        r=self.run_http([(0,delta(text,finish='stop')+DONE)],version='v5');self.assertEqual(r['job']['status'],'completed_pending_review');self.assertEqual(r['proposal'],proposal);self.assertTrue(r['expansion']['derived_from_raw']);self.assertFalse(r['expansion']['semantic_repair']);self.assertIn('quote_bindings',r['proposal-expanded']['valuable_views'][0]);self.assertNotIn('quote_bindings',r['proposal']['valuable_views'][0])

    def test_malformed_sse_event_preserves_raw_and_stays_partial(self):
        wire=b'data: {invalid-json}\n\n';r=self.run_http([(0,wire)]);self.assertEqual(r['transmission']['state'],'partial');self.assertEqual(r['job']['remote_completion_state'],'unknown_remote_completion');self.assertEqual((Path(r['job']['artifact_dir'])/'response-sse.raw').read_bytes(),wire)

    def test_event_is_flushed_before_slow_response_completes(self):
        text=json.dumps(self.proposal());first=delta(text[:40])
        with http_fake([(0,first),(.3,delta(text[40:],finish='stop')+DONE)]) as (url,state),patch('web.services.video_model.frozen',return_value=False):
            self.q.configure({'execution_enabled':True,'base_url':url,'model_name':'engineering-fake-only','transport_protocol':'sse_v1'});self.q.execute(self.job['id']);thread=threading.Thread(target=self.q.tick);thread.start();deadline=time.monotonic()+2;observed=False
            try:
                while time.monotonic()<deadline:
                    job=self.q.get(self.job['id']);out=Path(job['artifact_dir']) if job['artifact_dir'] else None
                    if out and (out/'transmission.json').exists() and json.loads((out/'transmission.json').read_text()).get('events')==1:
                        self.assertEqual((out/'response-sse.raw').read_bytes(),first);self.assertEqual(job['status'],'running');observed=True;break
                    time.sleep(.005)
            finally:thread.join(timeout=3)
            self.assertTrue(observed);self.assertEqual(state['calls'],1);self.assertEqual(self.q.get(self.job['id'])['status'],'completed_pending_review')


class VideoCompactTests(TestCase):
    setUp=context.VideoContextTests.setUp
    prepare=context.VideoContextTests.prepare
    binding=context.VideoContextTests.binding
    def test_compact_pool_roundtrip_preserves_conditions_stage_and_full_context(self):
        self.prepare();v4=context.VideoContextTests.proposal(self);p=compact(v4);self.q.configure({'output_schema_version':'v5'});out=self.root/'v5';out.mkdir();_,supplied=self.q.payload(self.job,self.q.settings(),out);r=self.q.validate(self.job,p,supplied)
        self.assertTrue(r['citation_check_pass'],r['errors']);self.assertFalse(r['overall_semantic_acceptance']);self.assertEqual(len(r['context_review']['available_source_segments']),8)
        c=r['context_review']['items'][0]['conditions'];self.assertEqual((c[1]['modality'],c[1]['state']),('recommended','pending'));self.assertEqual(len(p['evidence']),8);self.assertLess(len(json.dumps(p,ensure_ascii=False)),len(json.dumps(v4,ensure_ascii=False)))

    def test_invalid_duplicate_unused_or_unresolved_evidence_fails(self):
        self.prepare();original=compact(context.VideoContextTests.proposal(self));self.q.configure({'output_schema_version':'v5'});out=self.root/'v5';out.mkdir();_,supplied=self.q.payload(self.job,self.q.settings(),out)
        for change in ('id','quote','ref','unused'):
            p=copy.deepcopy(original)
            if change=='id':p['evidence'].append(copy.deepcopy(p['evidence'][0]))
            if change=='quote':p['evidence'][0]['quote']='原文不存在'
            if change=='ref':p['valuable_views'][0]['evidence_refs']=['unknown']
            if change=='unused':p['evidence'].append({'id':'unused','source_line':1,'quote':'不是原文'})
            self.assertFalse(self.q.validate(self.job,p,supplied)['citation_check_pass'])

    def test_v5_cannot_mix_inline_quotes_with_evidence_refs(self):
        self.prepare();p=compact(context.VideoContextTests.proposal(self));self.q.configure({'output_schema_version':'v5'});out=self.root/'v5';out.mkdir();_,supplied=self.q.payload(self.job,self.q.settings(),out)
        p['valuable_views'][0]['quote_bindings']=[{'source_line':1,'quote':'cannot silently overwrite raw field'}]
        r=self.q.validate(self.job,p,supplied);self.assertFalse(r['citation_check_pass']);self.assertTrue(any('unexpected field' in e for e in r['errors']))
