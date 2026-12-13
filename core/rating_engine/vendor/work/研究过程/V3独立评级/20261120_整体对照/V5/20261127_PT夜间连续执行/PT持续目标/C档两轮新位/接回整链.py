"""Evaluate the new outer level after advancing past the old PT price while protecting DL and LK."""
from pathlib import Path
import json
import runpy
import subprocess
import sys

HERE=Path(__file__).resolve().parent
TARGET=HERE.parent
EVIDENCE=HERE/'开发核验.py'
model=runpy.run_path(str(EVIDENCE))
scope,guard,BASE=(model[k] for k in ('scope','guard','BASE'))
pipeline=runpy.run_path(str(TARGET/'实体穿回再验/实际门禁.py'))
ENGINE=pipeline['NATIVE']


def decisions(role, manifest):
    archive=HERE/'真实固定门禁'/role
    archive.mkdir(exist_ok=True,parents=True)
    cases={}
    for row,p,reading in model['rows'](role):
        market=row['dataset']
        eligible=p['grades']['dl']=='S' and p['grades']['pt'] in ('A','B')
        if eligible and not reading:
            raw=model['native_read']/role/(row['id']+'.json')
            earlier=scope.read(raw)
            assert earlier['input_sha']==scope.scope.digest(market)
            eligible=earlier['reading'] is None and earlier['prediction']==p
        proof,_=model['scan_history'](market,p,reading) if eligible else (None,None)
        chosen=bool(proof)
        case=dict(row=row,before=p,chosen=bool(chosen))
        if chosen:
            case.update(path=archive/(row['id']+'.json'),
                        report=dict(manifest=manifest,market=scope.scope.digest(market),proof=proof))
        cases[row['id']]=case
    return cases


def reusable_c(path,prior,signature):
    if not path.exists():
        return None
    old=scope.read(path)
    engine=pipeline['engine']
    seal=old['stamp']
    sources=(scope.sha(ENGINE),scope.sha(ENGINE.parent/'运行-首轮.py'))
    if (seal['scope']==scope.sha(scope.ACTIVE) and seal['experiment'] in sources
            and seal['worker']==scope.sha(engine['WORKER'])
            and seal['base']==scope.sha(engine['BASE'].parent/'研究库230全链核验.json')
            and old['market_sha']==signature and old['control']==prior and old['target']=='C'
            and all(old['checks'].values())):
        return {k:old[k] for k in ('prediction','control','checks','unrestricted_result','trace')}
    return None


def execute(cases):
    need=[]
    results={}
    for ident,c in cases.items():
        if not c['chosen']:
            continue
        path,report,prior=(c[k] for k in ('path','report','before'))
        if path.exists():
            ack=scope.read(path)
            assert all(ack[k]==v for k,v in report.items())
            results[ident]=ack['result']
            continue
        old=pipeline['OLD_RECEIPTS']/(ident+'.json')
        reuse=reusable_c(old,prior,report['market'])
        if reuse is None:
            need.append((ident,path,report,dict(market=c['row']['dataset'],baseline=dict(previous=prior,grade='C'))))
        else:
            scope.save_once(path,dict(report,result=reuse,reused=scope.sha(old)))
            results[ident]=reuse
    print(len(results),'sealed or reused',len(need),'new',flush=True)
    if not need:
        return results
    with subprocess.Popen([sys.executable,'-I','-B',str(ENGINE),'worker'],
                          stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True) as child:
        try:
            for ident,path,report,req in need:
                child.stdin.write(json.dumps(req,allow_nan=False)+'\n')
                child.stdin.flush()
                line=child.stdout.readline()
                if not line:
                    raise RuntimeError(f'No actual local grade receipt for {ident}')
                result=json.loads(line)
                scope.save_once(path,dict(report,result=result))
                results[ident]=result
        finally:
            child.stdin.close()
        assert child.wait(timeout=25)==0
    return results


def run(role):
    assert role in ('development','validation')
    lock=dict(scope=scope.sha(scope.ACTIVE),release=scope.scope.RELEASE,
              code={str(f):scope.sha(f) for f in (Path(__file__),EVIDENCE,BASE,ENGINE)},
              criterion='The early trial cannot reach either of the two later outer levels, the fixed launch has not touched the newer level, and corresponding PT windows have no third trial')
    pin=HERE/'两轮新位规则封存.json'
    if role=='development':
        scope.save_once(pin,lock)
    else:
        assert scope.read(pin)==lock and scope.read(HERE/'development两轮整链.json')['advance']
    cases=decisions(role,lock)
    receipts=execute(cases)
    ref={i:r['row']['reference'] for i,r in cases.items()}
    old={i:r['before'] for i,r in cases.items()}
    new=old.copy()
    diff={}
    for i,proof in receipts.items():
        prior,q=old[i],proof['prediction']
        assert guard['point'](prior)==guard['point'](q)
        assert all(prior['grades'][d]==q['grades'][d] for d in ('dl','lk'))
        new[i]=q
        if q!=prior:
            diff[i]=q
    a,b=[guard['score'](p,ref) for p in (old,new)]
    assert a==scope.read(BASE)['role_scores'][role]['candidate']
    advance=(b['prefix']['pt']['correct']>a['prefix']['pt']['correct'] and b['whole']['correct']>=a['whole']['correct'])
    scope.save_once(HERE/(role+'两轮整链.json'),dict(role=role,seal=lock,baseline=a,candidate=b,
        count=len(receipts),changed=diff,advance=advance))
    print(role,[(x['prefix']['pt']['correct'],x['whole']['correct']) for x in (a,b)],flush=True)


if __name__=='__main__':
    run(sys.argv[1])
