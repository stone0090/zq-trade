"""Propose B when the same completed candle erases old tests on the band and on its center."""
from collections import Counter
from pathlib import Path
import json
import runpy
import subprocess
import sys

HERE=Path(__file__).resolve().parent
TARGET=HERE.parent
FACT=HERE/'行情核验.py'
NATIVE=TARGET/'真实门禁上限/运行.py'
OLD_RECEIPTS=NATIVE.parent/'逐例回执'
check=runpy.run_path(str(FACT))
scope,guard,BASE=(check[d] for d in ('scope','guard','BASE'))
engine=runpy.run_path(str(NATIVE))


def propose(fact):
    if not fact:
        return False
    whole=fact['direct']
    center=fact['points'][1]
    proof=fact['supported']
    if not (proof['whole_three'] and proof['center_three']
            and whole['returned']==center['returned']):
        return False
    return len(set(whole['before']) & set(center['before']))>=3


def verified_prior(path,p,digest):
    if not path.exists():
        return None
    old=scope.read(path)
    stamp=old['stamp']
    replay=engine['WORKER']
    archived_source=NATIVE.parent/'运行-首轮.py'
    pinned=(stamp['scope']==scope.sha(scope.ACTIVE) and stamp['worker']==scope.sha(replay)
            and stamp['base']==scope.sha(engine['BASE'].parent/'研究库230全链核验.json')
            and stamp['experiment'] in (scope.sha(NATIVE),scope.sha(archived_source)))
    if pinned and old['market_sha']==digest and old['target']=='B' and all(old['checks'].values()) and old['control']==p:
        return {k:old[k] for k in ('prediction','control','checks','unrestricted_result','trace')}
    return None


def run(role):
    assert role in ('development','validation')
    data=HERE/'开发实体穿回.json'
    sealed=HERE/'规则封存.json'
    lock=dict(scope=scope.sha(scope.ACTIVE),release=scope.scope.RELEASE,
        sources={str(p):scope.sha(p) for p in (BASE,FACT,data,Path(__file__),NATIVE)},
        rule='same body returns through band and center after the same three completed visits; fewer than two renewed tests')
    if role=='development':
        stored=scope.read(data)
        assert stored['source']==scope.sha(FACT) and stored['checkpoint']==scope.sha(BASE)
        scope.save_once(sealed,lock)
    else:
        stored=None
        assert scope.read(sealed)==lock
        assert scope.read(HERE/'development穿回整链.json')['advance']
    baseline,ref,candidates,results,queue={},{},{},{},[]
    folder=HERE/'真实门禁'/role
    folder.mkdir(exist_ok=True,parents=True)
    for row,p,reading in check['rows'](role):
        i=row['id']
        baseline[i],ref[i]=p,row['reference']
        if not reading or p['grades']['pt']!='A':
            continue
        m=row['dataset']
        detail=stored['records'][i]['evidence'] if stored is not None and i in stored['records'] else check['evidence'](m,p,reading)
        if not propose(detail):
            continue
        candidates[i]=detail
        path=folder/(i+'.json')
        digest=scope.scope.digest(m)
        common=dict(seal=lock,digest=digest,fact=detail)
        if path.exists():
            saved=scope.read(path)
            assert all(saved[k]==v for k,v in common.items())
            results[i]=saved['result']
            continue
        prior=OLD_RECEIPTS/(i+'.json')
        cache=verified_prior(prior,p,digest)
        if cache is not None:
            scope.save_once(path,dict(common,result=cache,reused=scope.sha(prior)))
            results[i]=cache
            continue
        queue.append((i,path,common,dict(market=m,baseline=dict(previous=p,grade='B'))))
    print(role,len(candidates),'candidates',len(queue),'new runs',flush=True)
    if queue:
        with subprocess.Popen([sys.executable,'-I','-B',str(NATIVE),'worker'],
                              stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True) as child:
            try:
                for i,path,common,req in queue:
                    child.stdin.write(json.dumps(req,ensure_ascii=False,allow_nan=False)+'\n')
                    child.stdin.flush()
                    answer=child.stdout.readline()
                    if not answer:
                        raise RuntimeError(f'PT return rating missing {i}')
                    q=json.loads(answer)
                    scope.save_once(path,dict(common,result=q))
                    results[i]=q
            finally:
                child.stdin.close()
            assert child.wait(timeout=25)==0
    after=baseline.copy()
    changed={}
    categories=Counter()
    for i,r in results.items():
        p,q=baseline[i],r['prediction']
        assert guard['point'](p)==guard['point'](q)
        assert all(p['grades'][d]==q['grades'][d] for d in ('dl','lk'))
        categories['measured' if all(r['checks'].values()) else 'kept_for_parity']+=1
        after[i]=q
        if p!=q:
            changed[i]=q
    old,new=[guard['score'](d,ref) for d in (baseline,after)]
    assert old==scope.read(BASE)['role_scores'][role]['candidate']
    advance=(new['prefix']['pt']['correct']>old['prefix']['pt']['correct']
             and new['whole']['correct']>=old['whole']['correct'])
    scope.save_once(HERE/(role+'穿回整链.json'),dict(role=role,seal=lock,
        counts=dict(categories),baseline=old,candidate=new,changed=changed,advance=advance))
    print(role,dict(categories),[(q['prefix']['pt']['correct'],q['whole']['correct']) for q in (old,new)],flush=True)


if __name__=='__main__':
    run(sys.argv[1])
