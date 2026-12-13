"""Admit an inward PT edge only when a completed visit still belongs to the old object."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
import runpy
import subprocess
import sys

HERE=Path(__file__).resolve().parent
NIGHT=HERE.parents[1]
ENGINE=HERE/'实际评档.py'
POLICY=HERE/'摆动独立提名.py'
v3=runpy.run_path(str(ENGINE))
shape=runpy.run_path(str(POLICY))
scope=shape['scope']
guard=runpy.run_path(str(NIGHT/'55_旧库固定分母与DL逐例锁.py'))
BASE=NIGHT/'PT整库验收/合并候选'
FACTS=NIGHT/'PT分档230/行情事实'
SEAL=HERE/'同对象补轮封存.json'


def compatible(candles,side,original,new):
    """Check only the frozen market. Keep any later independent price object separate."""
    sign=1 if side=='long' else -1
    old_inner=min(sign*x for x in original)
    next_inner=min(sign*x for x in new['band'])
    if next_inner>=old_inner:
        return 'no_inward_touch_edge'
    lo,hi=original
    if not any(candles[k]['High']>=lo and candles[k]['Low']<=hi
               for e in new['events'] for k in e['contacts']):
        return 'no_common_visit'
    return 'same_object'


def stage(role):
    assert role in ('development','validation')
    lock=dict(scope=scope.sha(scope.ACTIVE),release=scope.scope.RELEASE,
              code={str(p):scope.sha(p) for p in (Path(__file__),ENGINE,POLICY,
                                            HERE/'实际新边界封存-v3.json')},
              branch='fill_missing_witness', require='inward touch edge with a shared trade-range visit')
    if role=='development':
        scope.save_once(SEAL,lock)
        report=scope.read(HERE/'摆动独立提名开发.json')
        assert report['scope']==lock['scope'] and report['code']==scope.sha(POLICY)
        existing=report['observations']
    else:
        assert scope.read(SEAL)==lock
        prior_result=scope.read(HERE/'development同对象补轮.json')
        assert prior_result['lock']==lock and prior_result['advance']
        existing=None
    archive=HERE/'实际回执-v3'/role
    archive.mkdir(parents=True,exist_ok=True)
    comparisons=[]
    accepted={}
    choices=Counter()
    original_lock=scope.read(HERE/'实际新边界封存-v3.json')
    assert original_lock['scope']==lock['scope'] and original_lock['sources'][str(ENGINE)]==scope.sha(ENGINE)
    for row in scope.load_split(role):
        ident=row['id']
        cached=scope.read(FACTS/role/(ident+'.json'))
        p=cached['prediction']
        assert p==scope.read(BASE/role/(ident+'.json'))['prediction']
        market=row['dataset']
        assert cached['input_sha']==scope.scope.digest(market)
        reading=cached['reading']
        comparisons.append((row,p))
        if not reading or p['grades']['dl']!='S' or p['grades']['pt'] not in ('A','B'):
            continue
        a,b=reading['prelaunch']
        assert a<b<p['bar']
        quote=cached['reading']['band']
        history=market['bars'][a:b+1]
        pool=(existing[ident] if existing is not None else shape['select'](history,p['direction'],quote))
        proposal=pool['offered'].get(lock['branch'])
        if not proposal:
            choices['no_proof_to_add']+=1
            continue
        result=compatible(history,p['direction'],quote,proposal)
        choices[result]+=1
        if result=='same_object':
            accepted[ident]=dict(market=market,baseline=dict(incumbent=p,
                published=row['published'],old_reading=reading,offer=proposal))
    work=[]
    report={}
    for i,req in accepted.items():
        path=archive/(i+'.json')
        if not path.exists():
            work.append((path,req))
    assert not work or role=='validation'
    print(role,'shape branch eligible',len(accepted),'new replays',len(work),flush=True)

    def batch(items):
        if not items:
            return
        with subprocess.Popen([sys.executable,'-I','-B',str(ENGINE),'worker'],
                            stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True) as worker:
            try:
                for p,request in items:
                    worker.stdin.write(json.dumps(request,ensure_ascii=False,allow_nan=False)+'\n')
                    worker.stdin.flush()
                    line=worker.stdout.readline()
                    if not line:
                        raise RuntimeError(f'No fixed-entry PT treatment receipt for {p.stem}')
                    r=json.loads(line)
                    scope.save_once(p,dict(lock=original_lock,offer=request['baseline']['offer'],
                                  input=scope.scope.digest(request['market']),treatment=r))
            finally:
                worker.stdin.close()
            assert worker.wait(timeout=25)==0
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(batch,(work[i::2] for i in range(2))))

    refs={}
    before={}
    after={}
    delta=Counter()
    for row,p in comparisons:
        i=row['id']
        refs[i]=row['reference']
        before[i]=after[i]=p
        if i not in accepted:
            continue
        req=accepted[i]
        receipt=scope.read(archive/(i+'.json'))
        assert receipt['lock']==original_lock and receipt['offer']==req['baseline']['offer']
        assert receipt['input']==scope.scope.digest(req['market'])
        new=receipt['treatment']['prediction']
        assert guard['point'](p)==guard['point'](new)
        assert all(p['grades'][k]==new['grades'][k] for k in ('dl','lk'))
        after[i]=new
        if new!=p:
            orig=guard['record'](refs[i],p)
            final=guard['record'](refs[i],new)
            old_result,new_result=orig['prefix'].get('pt'),final['prefix'].get('pt')
            delta.update(gain=old_result is False and new_result is True,
                         loss=old_result is True and new_result is False)
            report[i]=new
    before_score=guard['score'](before,refs)
    score=guard['score'](after,refs)
    advanced=score['prefix']['pt']['correct']>before_score['prefix']['pt']['correct'] and                 score['whole']['correct']>=before_score['whole']['correct']
    output=dict(role=role,lock=lock,counts=dict(choices),delta=dict(delta),baseline=before_score,
                candidate=score,changes=report,advance=advanced)
    scope.save_once(HERE/(role+'同对象补轮.json'),output)
    print(role,dict(choices),dict(delta),[(v['prefix']['pt']['correct'],v['whole']['correct'])
                     for v in (before_score,score)],flush=True)


if __name__=='__main__':
    stage(sys.argv[1])
