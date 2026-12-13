"""Replay an earlier view nominated by actual market tests at the higher price cleared by the fixed bar."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
import runpy
import subprocess
import sys

HERE=Path(__file__).resolve().parent
TARGET=HERE.parent
EVIDENCE=HERE/'开发取证-归属后.py'
ENGINE=TARGET/'价带双边界/实际评档-早窗证据.py'
model=runpy.run_path(str(EVIDENCE))
scope,guard,BASE=(model[k] for k in ('scope','guard','BASE'))


def run(role):
    assert role in ('development','validation')
    pin=HERE/'实际穿价反推封存.json'
    lock=dict(scope=scope.sha(scope.ACTIVE),release=scope.scope.RELEASE,
              code={str(q):scope.sha(q) for q in (Path(__file__),EVIDENCE,ENGINE,BASE,model['phase']['PAIR_LOCK'])},
              rule='First marked price of a pre-boundary retest nominates the start; the full structure has a prior and post-boundary retest and the frozen body crosses the full higher PT band')
    if role=='development':
        scope.save_once(pin,lock)
    else:
        assert scope.read(pin)==lock and scope.read(HERE/'development反推实际整链.json')['advance']
    policy=scope.read(model['phase']['PAIR_LOCK'])
    before, gt, results, queue = {}, {}, {}, []
    storage=HERE/'实际回执'/role
    storage.mkdir(exist_ok=True,parents=True)
    for row,p,r in model['rows'](role):
        i,m=row['id'],row['dataset']
        before[i],gt[i]=p,row['reference']
        if not r or p['grades']['pt']!='B':
            continue
        source='|'.join((m['market'],m['symbol'].upper(),row['cluster']))
        range_model=policy['groups'][source] if role=='development' else policy['full']
        q=model['nominate'](m,p,r,range_model)
        if q is None:
            continue
        path=storage/(i+'.json')
        receipt=dict(lock=lock,market=scope.scope.digest(m),offer=q)
        if path.exists():
            known=scope.read(path)
            assert all(known[k]==v for k,v in receipt.items())
            results[i]=known['result']
            continue
        req=dict(market=m,baseline=dict(published=row['published'],incumbent=p,old_reading=r,offer=q,view=q['span']))
        queue.append((i,path,receipt,req))
    print(role,len(queue),'new actual runs',flush=True)

    def batch(tasks):
        with subprocess.Popen([sys.executable,'-I','-B',str(ENGINE),'worker'],
                              stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True) as child:
            try:
                for i,path,receipt,req in tasks:
                    child.stdin.write(json.dumps(req,allow_nan=False)+'\n')
                    child.stdin.flush()
                    answer=child.stdout.readline()
                    if not answer:
                        raise RuntimeError(f'No actual PT score for {i}')
                    trace=json.loads(answer)
                    scope.save_once(path,dict(receipt,result=trace))
                    results[i]=trace
            finally:
                child.stdin.close()
            assert child.wait(timeout=25)==0
    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(batch,(queue[k::3] for k in range(min(3,len(queue))))))
    after=before.copy()
    changes={}
    counts=Counter()
    for i,x in results.items():
        old,p=before[i],x['prediction']
        assert guard['point'](p)==guard['point'](old)
        assert all(p['grades'][d]==old['grades'][d] for d in ('dl','lk'))
        counts[x['reason']]+=1
        if p['grades']['pt']!='A':
            continue
        after[i]=p
        changes[i]=p
    a,b=[guard['score'](q,gt) for q in (before,after)]
    assert a==scope.read(BASE)['role_scores'][role]['candidate']
    advance=b['prefix']['pt']['correct']>a['prefix']['pt']['correct'] and b['whole']['correct']>=a['whole']['correct']
    scope.save_once(HERE/(role+'反推实际整链.json'),dict(role=role,seal=lock,baseline=a,candidate=b,
                    changed=changes,counts=dict(counts),advance=advance))
    print(role,dict(counts),[(x['prefix']['pt']['correct'],x['whole']['correct']) for x in (a,b)],flush=True)


if __name__=='__main__':
    run(sys.argv[1])
