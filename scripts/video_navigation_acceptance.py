"""Durable full-app navigation fixture, no lifespan/workers or remote requests."""
import os,sys,json,hashlib,base64,zlib,struct
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
RUNTIME=ROOT/'data/research-acceptance/p77';RUNTIME.mkdir(parents=True,exist_ok=True)
os.environ.update(ZQ_DATA_DIR=str(RUNTIME),ZQ_DB_PATH=str(RUNTIME/'zqtrade.db'),
    ZQ_VIDEO_DIR=str(RUNTIME/'videos'),ZQ_SCHEDULER_ENABLED='0',ZQ_IMPORT_LABELED_CASES='0',
    ZQ_VIDEO_MODEL_COMPARISON_FREEZE='1',ZQ_VIDEO_CASE_REVIEW_ENABLED='0')
from unittest.mock import patch
network=patch('requests.sessions.Session.request',side_effect=AssertionError('P77 remote HTTP disabled'));network.start()
from web.database import init_db
init_db()
from web.services.video_research import store
s=store();out=RUNTIME/'video-model-artifacts/p77-navigation/attempt';out.mkdir(parents=True,exist_ok=True)
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(name,data):(out/name).write_text(json.dumps(data,ensure_ascii=False))
frame=RUNTIME/'navigation-fixture.png'
def chunk(kind,value):return struct.pack('!I',len(value))+kind+value+struct.pack('!I',zlib.crc32(kind+value))
frame.write_bytes(b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('!2I5B',64,48,8,2,0,0,0))+chunk(b'IDAT',zlib.compress((b'\x00'+b'\x44\x99\xcc'*64)*48))+chunk(b'IEND',b''))
segments=[{'source_line':1,'start':0,'end':1,'text':'P77合成导航夹具，非课程证据或GT'}]
frames=[{'frame_id':0,'actual_seconds':.5,'sha256':sha(frame),'path':str(frame)}]
bundle=RUNTIME/'navigation-evidence.json';bundle.write_text(json.dumps({'transcript':{'segments':segments},'frames':[{'time_seconds':.5,'path':str(frame),'sha256':sha(frame)}]},ensure_ascii=False))
manifest={'bundle_sha256':sha(bundle),'segments':segments,'provided_frames':frames};save('input-manifest.json',manifest)
(out/'input-bundle.json').write_bytes(bundle.read_bytes())
proposal={'valuable_views':[{'id':'p77-view','claim':'合成导航夹具：只验证页面链接，非交易观点','frame_ids':[0],'conditions':[]}],'cross_partition_dependencies':[]}
save('response-content.txt',proposal);save('response-assembled.json',{'choices':[{'message':{'content':(out/'response-content.txt').read_text()}}]})
save('request.json',{'messages':[{}, {'content':[{'type':'text','text':json.dumps(manifest)},{'type':'image_url','image_url':{'url':'data:image/png;base64,'+base64.b64encode(frame.read_bytes()).decode()}}]}]})
save('parameters.json',{'request_sha256':sha(out/'request.json'),'actually_sent':False});save('validation.json',{'citation_check_pass':False})
with s.connect() as c:
 c.execute("INSERT OR IGNORE INTO videos(id,source_kind,stage,root,error) VALUES('p77-video','weekly_video','indexed',?,'合成导航夹具，非真实获取')",(str(RUNTIME/'videos'),))
 c.execute("INSERT OR IGNORE INTO model_jobs(id,video_id,bundle_sha256,bundle_path,status,missing_evidence,artifact_dir) VALUES('p77-navigation','p77-video',?,?,'rejected','[]',?)",(sha(bundle),str(bundle),str(out)))
from web.app import app
import uvicorn
if __name__=='__main__':uvicorn.run(app,host='127.0.0.1',port=8078,lifespan='off',log_level='warning')
