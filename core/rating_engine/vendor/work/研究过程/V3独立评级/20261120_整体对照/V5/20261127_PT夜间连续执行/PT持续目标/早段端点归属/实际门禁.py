"""Score the earlier-window PT treatment against the frozen 118/159 candidate."""
from pathlib import Path
from statistics import median
import json
import runpy
import subprocess
import sys

HERE=Path(__file__).resolve().parent
NIGHT=HERE.parents[1]
WORKER=HERE.parent/'价带双边界/实际评档-早窗证据.py'
TRIAL=HERE/'早窗取证.py'
IN=HERE/'开发早窗取证.json'
probe=runpy.run_path(str(TRIAL))
scope=probe['scope']
judge=runpy.run_path(str(NIGHT/'55_旧库固定分母与DL逐例锁.py'))
FACTS=NIGHT/'PT分档230/行情事实'
BASE=NIGHT/'PT整库验收/合并候选'


def incumbent_overrides(role):
    f=HERE.parent
    c=scope.read(f/'C档有效外沿'/(role+'门禁成绩.json'))
    a=scope.read(f/'同段归属'/(role+'左段已闭合.json'))
    r=scope.read(f/'穿越后恢复'/(role+'门禁.json'))
    e=scope.read(f/'价带双边界'/(role+'同对象补轮.json'))
    return {**{i:z['prediction'] for i,z in c['touched'].items()},
            **{i:z['proposed'] for i,z in a['decisions'].items() if z['accepted']},
            **{i:z['prediction'] for i,z in r['treatment'].items()},**e['changes']}


def offer(market,old,proposal):
    a,b=proposal['span']
    normalized=probe['normalize'](market['bars'][a:b+1],old['direction'])
    unit=median(r['High']-r['Low'] for r in normalized[-64:])
    assert unit>0 and len(proposal['events'])>=3
    depth=min((normalized[e['peak']]['High']-normalized[e['away']]['Close'])/unit for e in proposal['events'])
    assert depth>0
    return {**proposal,'weakest_retreat':depth}


def measure(role):
    assert role in ('development','validation')
    old=incumbent_overrides(role)
    lock=dict(scope=scope.sha(scope.ACTIVE),release=scope.scope.RELEASE,
              sources={str(f):scope.sha(f) for f in (Path(__file__),WORKER,TRIAL,probe['PAIR_LOCK'],IN)})
    if role=='development':
        artifact=scope.read(IN)
        assert artifact['scope']==lock['scope'] and artifact['code']==scope.sha(TRIAL)
        proposals=artifact['proposals']
        scope.save_once(HERE/'较早窗口封存.json',lock)
    else:
        assert scope.read(HERE/'较早窗口封存.json')==lock
        assert scope.read(HERE/'development早窗整链.json')['advance']
        proposals={}
        rule=scope.read(probe['PAIR_LOCK'])
    base={}
    answers={}
    refs={}
    eligible={}
    rows=scope.load_split(role)
    for r in rows:
        i=r['id']
        current=scope.read(BASE/role/(i+'.json'))['prediction']
        incumbent=old.get(i,current)
        base[i]=answers[i]=incumbent
        refs[i]=r['reference']
        if incumbent!=current:
            continue
        req=scope.read(FACTS/role/(i+'.json'))
        assert req['prediction']==current and req['input_sha']==scope.scope.digest(r['dataset'])
        reading=req['reading']
        if not reading or incumbent['grades']['dl']!='S' or incumbent['grades']['pt'] not in ('A','B'):
            continue
        proposal=proposals.get(i) if role=='development' else probe['choose'](
            r['dataset'],incumbent,reading,rule['full'])[0]
        if not proposal:
            continue
        changed=offer(r['dataset'],incumbent,proposal)
        eligible[i]=dict(market=r['dataset'],baseline=dict(published=r['published'],incumbent=incumbent,
                         old_reading=reading,offer=changed,view=proposal['span']))
    log=HERE/'实际回执'/role
    log.mkdir(parents=True,exist_ok=True)
    work={i:x for i,x in eligible.items() if not (log/(i+'.json')).exists()}
    print(role,len(eligible),'eligible',len(work),'new',flush=True)
    if work:
        with subprocess.Popen([sys.executable,'-I','-B',str(WORKER),'worker'],
                            stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True) as child:
            try:
                for i,req in work.items():
                    child.stdin.write(json.dumps(req,ensure_ascii=False,allow_nan=False)+'\n')
                    child.stdin.flush()
                    response=child.stdout.readline()
                    if not response:
                        raise RuntimeError(f'No earlier-window PT receipt for {i}')
                    scope.save_once(log/(i+'.json'),dict(lock=lock,treatment=json.loads(response),
                        proof=req['baseline']['offer'],input=scope.scope.digest(req['market'])))
            finally:
                child.stdin.close()
            assert child.wait(timeout=25)==0
    altered={}
    for i,r in eligible.items():
        receipt=scope.read(log/(i+'.json'))
        assert receipt['lock']==lock and receipt['proof']==r['baseline']['offer']
        assert receipt['input']==scope.scope.digest(r['market'])
        p=receipt['treatment']['prediction']
        assert judge['point'](p)==judge['point'](base[i])
        assert all(p['grades'][k]==base[i]['grades'][k] for k in ('dl','lk'))
        answers[i]=p
        if answers[i]!=base[i]:
            altered[i]=p
    before,after=[judge['score'](d,refs) for d in (base,answers)]
    advance=after['prefix']['pt']['correct']>before['prefix']['pt']['correct'] and         after['whole']['correct']>=before['whole']['correct']
    scope.save_once(HERE/(role+'早窗整链.json'),dict(lock=lock,role=role,advance=advance,
                       baseline=before,candidate=after,changed=altered))
    print(role,[(q['prefix']['pt']['correct'],q['whole']['correct']) for q in (before,after)],flush=True)


if __name__=='__main__':
    measure(sys.argv[1])
