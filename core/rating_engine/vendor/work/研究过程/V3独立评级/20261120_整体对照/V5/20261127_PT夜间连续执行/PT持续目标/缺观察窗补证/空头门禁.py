"""Verify an independently witnessed PT-only fallback window on the short grader."""
from pathlib import Path
from unittest.mock import patch
import json
import runpy
import subprocess
import sys

HERE=Path(__file__).resolve().parent
TARGET=HERE.parent
NIGHT=TARGET.parent
BUILD=HERE/'候选窗检查.py'
study=runpy.run_path(str(BUILD))
scope,guard=study['scope'],study['guard']
ref=runpy.run_path(str(NIGHT/'PT分档230/取证.py'))
core=ref['core']


def choose(result):
    if not result or result['side']!='short' or len(result['families'])!=1:
        return None
    family=result['families'][0]
    options=family['observations']
    if len({r['price'] for r in options})!=1 or len(options)<2 or not all(r['solid'] and r['settled'] for r in options):
        return None
    picked=max(options,key=lambda q:q['window'][0])
    return dict(picked,peaks=family['peaks'])


def experiment(req,deps,bank):
    from scripts.v3_benchmark.modular_v5.pt_signed_input import SignedPTInputProducer
    from scripts.v3_benchmark.modular_v5.pt_signed_runtime import review as signed_review
    from scripts.v3_benchmark.modular_v5.facts import plain
    market,parameters=req['market'],req['baseline']
    public,old,certificate=(parameters[k] for k in ('published','incumbent','certificate'))
    point=(old['bar'],old['direction'])
    assert point[1]=='short' and old['grades']['dl']=='S'
    point_context=deps.Context.freeze(market,*point)
    assert deps.digest(point_context.dataset)==old['entry_sha']
    control=ref['extract'](dict(market=market,baseline=public),deps,bank)
    if control['prediction']!=old or control['reading'] is not None:
        return plain(dict(prediction=old,status='control_mismatch'))
    owner=deps.membership
    native=owner.outer_clock.predict
    observed=[]

    def bind(snapshot,bundle):
        original=owner.pt_return_retest.review

        def review(data,k,direction,grades,head,stops,*args,**kwargs):
            assert (k,direction)==point
            result, proof=original(data,k,direction,grades,head,stops,*args,**kwargs)
            if result['pt'] not in ('A','B'):
                return result,proof
            ctx=deps.Context.freeze(data,k,direction)
            assert deps.digest(ctx.dataset)==old['entry_sha']
            producer=SignedPTInputProducer()
            before=producer.produce(ctx,head['selector'])
            if before.facts.get('reason')!='missing_parent':
                return result,proof
            assert producer._base[ctx.key]['main'] is None
            producer._base[ctx.key]={**producer._base[ctx.key],'main':certificate['window']}
            update, receipt=signed_review(data,k,direction,result,head,stops,producer,enabled=True,
                                          band_mode='candidate',close_tolerance=0)
            signed=receipt.get('normalization')
            if signed and signed['selected_band'][0]<=certificate['price']<=signed['selected_band'][1]:
                assert signed['parent_hypothesis']==certificate['window']
                observed.append(receipt)
                return update,receipt
            observed.append(dict(rejected=receipt))
            return result,proof

        with patch.object(owner.pt_return_retest,'review',review):
            return native(snapshot,bundle)
    menu=bank.engine.menu(market)
    with patch.object(owner.outer_clock,'predict',bind):
        candidate=deps.at(bank,market,menu,point,'S')
    assert all(old[k]==candidate[k] for k in ('bar','direction','entry_sha'))
    assert all(old['grades'][k]==candidate['grades'][k] for k in ('dl','lk'))
    accepted=bool(observed and 'normalization' in observed[-1])
    return plain(dict(prediction=candidate if accepted else old,status='measured' if accepted else 'unbound',
                      observations=observed))


def run(role):
    assert role in ('development','validation')
    pinned=HERE/'窗口门禁封存.json'
    preflight=HERE/'开发窗口补证.json'
    stage=study['study']
    base=stage['BASE']
    lock=dict(scope=scope.sha(scope.ACTIVE),release=scope.scope.RELEASE,
        sources={str(p):scope.sha(p) for p in (BUILD,preflight,base,Path(__file__),NIGHT/'PT分档230/取证.py')})
    if role=='development':
        saved=scope.read(preflight)
        assert saved['source']==scope.sha(BUILD)
        scope.save_once(pinned,lock)
    else:
        assert scope.read(pinned)==lock and scope.read(HERE/'development窗口门禁.json')['advance']
        saved=None
    results, before, gt, tasks = {}, {}, {}, []
    receipt_dir=HERE/'真实回执'/role
    receipt_dir.mkdir(exist_ok=True,parents=True)
    for row,p,reading in stage['rows'](role):
        i,m=row['id'],row['dataset']
        before[i],gt[i]=p,row['reference']
        if reading or p['direction']!='short' or p['grades']['dl']!='S' or p['grades']['pt'] not in ('A','B'):
            continue
        literal=scope.read(NIGHT/'PT分档230/行情事实'/role/(i+'.json'))
        if literal['prediction']!=p or literal['reading'] is not None:
            continue
        digest=scope.scope.digest(m)
        assert literal['input_sha']==digest
        if saved is not None:
            option=saved['records'].get(i,{}).get('result')
        else:
            option=study['compute'](m,p)
        certificate=choose(option)
        if not certificate:
            continue
        path=receipt_dir/(i+'.json')
        context=dict(lock=lock,market=digest,certificate=certificate)
        if path.exists():
            old=scope.read(path)
            assert all(old[k]==v for k,v in context.items())
            results[i]=old['result']
        else:
            tasks.append((i,path,context,dict(market=m,baseline=dict(published=row['published'],
                          incumbent=p,certificate=certificate))))
    print(role,len(tasks),'new actual windows',flush=True)
    if tasks:
        with subprocess.Popen([sys.executable,'-I','-B',str(Path(__file__)),'worker'],stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE,text=True) as child:
            try:
                for i,path,context,req in tasks:
                    child.stdin.write(json.dumps(req,allow_nan=False)+'\n')
                    child.stdin.flush()
                    line=child.stdout.readline()
                    if not line:
                        raise RuntimeError(f'No independent PT gate receipt for {i}')
                    r=json.loads(line)
                    scope.save_once(path,dict(context,result=r))
                    results[i]=r
            finally:
                child.stdin.close()
            assert child.wait(timeout=25)==0
    candidate=before.copy()
    changed={}
    wanted=scope.read(base)['role_scores'][role]['candidate']
    for i,r in results.items():
        q=r['prediction']
        p=before[i]
        assert guard['point'](p)==guard['point'](q)
        assert all(p['grades'][d]==q['grades'][d] for d in ('dl','lk'))
        candidate[i]=q
        if p!=q:
            changed[i]=q
    b,a=[guard['score'](q,gt) for q in (before,candidate)]
    assert b==wanted
    wins=a['prefix']['pt']['correct']>b['prefix']['pt']['correct'] and a['whole']['correct']>=b['whole']['correct']
    scope.save_once(HERE/(role+'窗口门禁.json'),dict(role=role,seal=lock,baseline=b,candidate=a,advance=wins,
        changed=changed,conditions={i:r['status'] for i,r in results.items()}))
    print(role,[(q['prefix']['pt']['correct'],q['whole']['correct']) for q in (b,a)],
           {i:r['status'] for i,r in results.items()},flush=True)


if __name__=='__main__':
    if sys.argv[1:] == ['worker']:
        with patch.object(core,'fixed_case',experiment):
            core.worker()
    else:
        run(sys.argv[1])
