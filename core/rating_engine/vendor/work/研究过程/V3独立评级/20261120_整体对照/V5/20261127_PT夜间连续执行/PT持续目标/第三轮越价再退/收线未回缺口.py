"""Test the grade consequence of a third test whose close leaves its gap displacement."""
from pathlib import Path
import json
import runpy
import subprocess
import sys

HERE=Path(__file__).resolve().parent
TARGET=HERE.parent
BUILD=HERE/'开发取证.py'
shape=runpy.run_path(str(BUILD))
scope,guard,BASE=(shape[k] for k in ('scope','guard','BASE'))
control=runpy.run_path(str(TARGET/'实体穿回再验/实际门禁.py'))
ENGINE=control['NATIVE']


def gate(data,p,reading):
    q=shape['witness'](data,p,reading)
    if not q:
        return None
    sign=1 if p['direction']=='long' else -1
    # Wick recovery may have occurred. This only asks whether the return
    # candle had actually closed back to the last settlement before the gap.
    return q if sign*(q['third_body'][1]-q['third_prior'])>0 else None


def run(role):
    assert role in ('development','validation')
    pin=HERE/'第三轮未回封存.json'
    rules=(Path(__file__),BUILD,BASE,ENGINE,TARGET/'实体穿回再验/实际门禁.py')
    lock=dict(scope=scope.sha(scope.ACTIVE),release=scope.scope.RELEASE,
         code={str(x):scope.sha(x) for x in rules},
         decision='Third independent test opens past both earlier peaks, trades back inside but closes before the original gap origin')
    if role=='development':
        scope.save_once(pin,lock)
    else:
        assert scope.read(pin)==lock and scope.read(HERE/'development未回整链.json')['advance']
    before,refs,results,queue={},{},{},[]
    folder=HERE/'实际回执'/role
    folder.mkdir(exist_ok=True,parents=True)
    for row,p,reading in shape['stage']['rows'](role):
        i,market=row['id'],row['dataset']
        before[i],refs[i]=p,row['reference']
        if not reading or p['grades']['pt']!='A':
            continue
        q=gate(market,p,reading)
        if not q:
            continue
        market_sha=scope.scope.digest(market)
        common=dict(lock=lock,market=market_sha,gap_return=q)
        path=folder/(i+'.json')
        if path.exists():
            got=scope.read(path)
            assert all(got[k]==v for k,v in common.items())
            results[i]=got['result']
            continue
        previous=control['OLD_RECEIPTS']/(i+'.json')
        reused=control['verified_prior'](previous,p,market_sha)
        if reused is not None:
            scope.save_once(path,dict(common,result=reused,reused=scope.sha(previous)))
            results[i]=reused
        else:
            req=dict(market=market,baseline=dict(previous=p,grade='B'))
            queue.append((i,path,req,common))
    print(role,len(results),'reuse/cached',len(queue),'new grade interventions',flush=True)
    if queue:
        with subprocess.Popen([sys.executable,'-I','-B',str(ENGINE),'worker'],stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE,text=True) as child:
            try:
                for i,path,req,common in queue:
                    child.stdin.write(json.dumps(req,allow_nan=False)+'\n')
                    child.stdin.flush()
                    line=child.stdout.readline()
                    if not line:
                        raise RuntimeError(f'Failed to reevaluate PT at fixed entry {i}')
                    result=json.loads(line)
                    scope.save_once(path,dict(common,result=result))
                    results[i]=result
            finally:
                child.stdin.close()
            assert child.wait(timeout=25)==0
    after=before.copy()
    changed={}
    for i,x in results.items():
        p,q=before[i],x['prediction']
        assert guard['point'](p)==guard['point'](q)
        assert all(p['grades'][d]==q['grades'][d] for d in ('dl','lk'))
        after[i]=q
        if p!=q:
            changed[i]=q
    first,last=[guard['score'](q,refs) for q in (before,after)]
    assert first==scope.read(BASE)['role_scores'][role]['candidate']
    advance=(last['prefix']['pt']['correct']>first['prefix']['pt']['correct']
             and last['whole']['correct']>=first['whole']['correct'])
    scope.save_once(HERE/(role+'未回整链.json'),dict(role=role,seal=lock,advance=advance,
         baseline=first,candidate=last,changed=changed,actual=len(results)))
    print(role,[(s['prefix']['pt']['correct'],s['whole']['correct']) for s in (first,last)],flush=True)


if __name__=='__main__':
    run(sys.argv[1])
