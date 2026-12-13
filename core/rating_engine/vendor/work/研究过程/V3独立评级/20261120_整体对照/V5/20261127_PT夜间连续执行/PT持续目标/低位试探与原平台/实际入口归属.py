"""Intervene in the original lower-probe membership gate only."""
from pathlib import Path
from unittest.mock import patch
import json
import runpy
import subprocess
import sys

HERE=Path(__file__).resolve().parent
TARGET=HERE.parent
NIGHT=TARGET.parent
SOURCE=HERE/'开发取证.py'
model=runpy.run_path(str(SOURCE))
scope,guard,BASE=(model[k] for k in ('scope','guard','BASE'))
capture=runpy.run_path(str(NIGHT/'PT分档230/取证.py'))
core=capture['core']


def experiment(req,deps,bank):
    from scripts.v3_benchmark.modular_v5.facts import plain

    m, packet=req['market'],req['baseline']
    incumbent=packet['incumbent']
    p=packet['published']
    facts=packet['offer']
    point=guard['point'](incumbent)
    assert deps.digest(deps.Context.freeze(m,*point[:2]).dataset)==point[2]
    normal=capture['extract'](dict(market=m,baseline=p),deps,bank)
    if normal['prediction']!=incumbent or normal['reading']!=packet['reading']:
        return plain(dict(prediction=incumbent,status='unreproduced_control',uses=[]))
    native=deps.membership.measure
    uses=[]

    def shaped(data,a,z,band,unit):
        original=native(data,a,z,band,unit)
        if [a,z]!=facts['chart'] or list(band)!=facts['band']:
            return original
        assert original==facts['unchanged_prior']
        assert all(data[k]==m['bars'][k] for k in range(a,point[0]+1))
        uses.append(original)
        return {**original,'flag':False}

    # The read-only extractor requires a result identical to the
    # production baseline. Use that extractor for control only; observe a
    # deliberate change on the fixed production scorer itself.
    owner=deps.membership
    menu=bank.engine.menu(m)
    control=deps.at(bank,m,menu,point[:2],incumbent['grades']['dl'])
    if control!=incumbent:
        return plain(dict(prediction=incumbent,status='fixed_production_control_differs',uses=[]))
    raw_outer=owner.outer_clock.predict
    trail=[]

    def observe(snapshot,bundle):
        inherited=owner.pt_return_retest.review
        def read(dataset,k,side,grades,*args,**kwargs):
            assert (k,side)==point[:2]
            assert deps.digest(deps.Context.freeze(dataset,k,side).dataset)==point[2]
            q,t=inherited(dataset,k,side,grades,*args,**kwargs)
            selected=t.get('PT_object_binding',{}).get('selected_band')
            if selected:
                trail.append(dict(band=selected,prob=t.get('prob'),grade=q['pt']))
            return q,t
        with patch.object(owner.pt_return_retest,'review',read):
            return raw_outer(snapshot,bundle)

    with patch.object(owner,'measure',shaped), patch.object(owner.outer_clock,'predict',observe):
        candidate=deps.at(bank,m,menu,point[:2],incumbent['grades']['dl'])
    assert guard['point'](candidate)==point
    assert all(candidate['grades'][d]==incumbent['grades'][d] for d in ('dl','lk'))
    fixed=bool(trail and trail[-1]['band']==packet['reading']['band']
                    and trail[-1]['prob']==packet['reading']['old_probability_B'])
    measured=bool(uses) and fixed
    return plain(dict(prediction=candidate if measured else incumbent,
          status='measured' if measured else 'gate_not_consumed_on_same_pt',uses=uses,trace=trail))


def run(role):
    assert role in ('development','validation')
    pin=HERE/'归属门禁实际入口封存.json'
    routes=(Path(__file__),SOURCE,BASE,Path(model['membership'].__file__),NIGHT/'PT分档230/取证.py')
    lock=dict(scope=scope.sha(scope.ACTIVE),release=scope.scope.RELEASE,
       sources={str(f):scope.sha(f) for f in routes},policy='same old PT selection and trained grade; ignore late two-probe replacement only if retained inside the old extent and both are crossed in one actual body')
    if role=='development':
        scope.save_once(pin,lock)
    else:
        assert scope.read(pin)==lock and scope.read(HERE/'development实际入口整链.json')['advance']
    prior,truth,queue,actual={},{},[],{}
    store=HERE/'真实入口回执'/role
    store.mkdir(exist_ok=True,parents=True)
    for row,p,r in model['rows'](role):
        i,m=row['id'],row['dataset']
        prior[i],truth[i]=p,row['reference']
        if not r or p['grades']['pt']!='B':
            continue
        facts=model['offer'](m,p,r)
        if facts is None:
            continue
        path=store/(i+'.json')
        capsule=dict(lock=lock,market=scope.scope.digest(m),offer=facts)
        if path.exists():
            cached=scope.read(path)
            assert all(cached[k]==v for k,v in capsule.items())
            actual[i]=cached['result']
        else:
            request=dict(market=m,baseline=dict(incumbent=p,published=row['published'],reading=r,offer=facts))
            queue.append((i,path,capsule,request))
    print(role,len(queue),'new experimental gates',flush=True)
    if queue:
        with subprocess.Popen([sys.executable,'-I','-B',str(Path(__file__)),'worker'],
                             stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True) as child:
            try:
                for i,path,proof,req in queue:
                    child.stdin.write(json.dumps(req,allow_nan=False)+'\n')
                    child.stdin.flush()
                    answer=child.stdout.readline()
                    if not answer:
                        raise RuntimeError(f'PT membership result missing {i}')
                    actual[i]=json.loads(answer)
                    scope.save_once(path,dict(proof,result=actual[i]))
            finally:
                child.stdin.close()
            assert child.wait(timeout=25)==0
    new=prior.copy()
    changes={}
    for i,x in actual.items():
        now=x['prediction']
        assert guard['point'](now)==guard['point'](prior[i])
        assert all(now['grades'][d]==prior[i]['grades'][d] for d in ('dl','lk'))
        new[i]=now
        if now!=prior[i]:
            changes[i]=now
    first,last=[guard['score'](p,truth) for p in (prior,new)]
    assert first==scope.read(BASE)['role_scores'][role]['candidate']
    advance=(last['prefix']['pt']['correct']>first['prefix']['pt']['correct']
            and last['whole']['correct']>=first['whole']['correct'])
    scope.save_once(HERE/(role+'实际入口整链.json'),dict(role=role,seal=lock,baseline=first,candidate=last,
        statuses={i:r['status'] for i,r in actual.items()},changed=changes,advance=advance))
    print(role,[(q['prefix']['pt']['correct'],q['whole']['correct']) for q in (first,last)],flush=True)


if __name__=='__main__':
    if sys.argv[1:]==['worker']:
        with patch.object(core,'fixed_case',experiment):
            core.worker()
    else:
        run(sys.argv[1])
