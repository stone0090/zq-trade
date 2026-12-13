"""Let the real PT grader inspect an independently supported earlier window."""
from concurrent.futures import ThreadPoolExecutor
from importlib.util import module_from_spec,spec_from_file_location
from pathlib import Path
import json
import runpy
import subprocess
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parent
STAGE=ROOT.parent
NIGHT=STAGE.parent
BASE=NIGHT/'PT整库验收'
spec=spec_from_file_location('audited_research_worker',BASE/'固定入口试验.py')
core=module_from_spec(spec)
spec.loader.exec_module(core)


def experiment(req,deps,bank):
    from core import teacher_v3_runtime as runtime
    from scripts.v3_benchmark.modular_v5.facts import plain

    dataset=req['market']
    packet=req['baseline']
    old=packet['previous']
    evidence=packet['proof']
    target=(old['bar'],old['direction'])
    assert target[1]=='long' and old['grades']['pt']=='B' and old['grades']['dl']=='S'
    context=deps.Context.freeze(dataset,*target)
    assert deps.digest(context.dataset)==old['entry_sha']
    new_start=evidence['pt_observation_span'][0]
    own=evidence['original_DL_span']
    assert new_start<own[0] and evidence['pt_observation_span'][1]==own[1]
    chart=bank.engine.menu(dataset)
    control=deps.at(bank,dataset,chart,target,'S')
    if control!=old:
        return dict(prediction=old,route='actual_untouched_stage_differed')
    outer=deps.membership.outer_clock.predict
    decisions=[]

    def scope(snap,bundle):
        review=deps.membership.pt_return_retest.review

        def bound(ds,k,side,grades,head,*args,**kwargs):
            assert (k,side)==target and deps.digest(deps.Context.freeze(ds,k,side).dataset)==old['entry_sha']
            before, trace=review(ds,k,side,grades,head,*args,**kwargs)
            if grades['pt']!='A' or before['pt']!='B':
                decisions.append({'reason':'no_same_stage_A_downgrade'})
                return before,trace
            real_structure=runtime.select_structure
            called=[]
            def extend(snapshot,chosen_side):
                result=real_structure(snapshot,chosen_side)
                if chosen_side==side and snapshot['sha256']==old['entry_sha']:
                    assert deps.digest(snapshot['dataset'])==old['entry_sha']
                    if not result.get('main') or result['main'][0]!=own[0]:
                        return result
                    called.append(result['main'])
                    return {**result,'main':[new_start,result['main'][1]]}
                return result

            with patch.object(runtime,'select_structure',extend):
                revised,new_trace=review(ds,k,side,grades,head,*args,**kwargs)
            selected=new_trace.get('PT_object_binding',{}).get('selected_band')
            center=sum(selected)/2 if selected else None
            correct_scope=bool(center is not None and packet['replacement_band'][0]<=center<=packet['replacement_band'][1])
            adopted=bool(called and correct_scope and revised['pt']=='A')
            decisions.append(dict(extended=bool(called),price_inside_proven_band=correct_scope,
                                  observed_letter=revised['pt'],original_grade=before['pt'],adopted=adopted))
            return (revised,new_trace) if adopted else (before,trace)

        with patch.object(deps.membership.pt_return_retest,'review',bound):
            return outer(snap,bundle)

    with patch.object(deps.membership.outer_clock,'predict',scope):
        result=deps.at(bank,dataset,chart,target,'S')
    assert all(result[k]==old[k] for k in ('bar','direction','entry_sha'))
    assert all(result['grades'][k]==old['grades'][k] for k in ('dl','lk'))
    return plain(dict(prediction=result,route='has_proof',decisions=decisions))


def driver(role):
    from pt_window_handoff import measure

    mod=runpy.run_path(str(NIGHT/'55_旧库固定分母与DL逐例锁.py'))
    scope=mod['scope']
    stamp=dict(code=scope.sha(Path(__file__)),input=scope.sha(STAGE/'取证.py'),
               proof=scope.sha(NIGHT/'PT技术验证/pt_window_handoff.py'),
               role_manifest=scope.sha(scope.ACTIVE))
    cases=scope.load_split(role)
    out=ROOT/role
    out.mkdir(exist_ok=True)
    pending=[]
    for row in cases:
        ident=row['id']
        path=out/(ident+'.json')
        if path.exists():
            assert scope.read(path)['stamp']==stamp
            continue
        d=scope.read(STAGE/'行情事实'/role/(ident+'.json'))
        prev=d['prediction']
        reading=d['reading']
        if not reading or reading['features']['completed']>=3 or prev['grades']['pt']!='B' or prev['direction']!='long':
            scope.save_once(path,dict(prediction=prev,route='no_selected_window_risk',stamp=stamp))
            continue
        args=dict(market=row['dataset'],at=prev['bar'],direction=prev['direction'],
                  dl=dict(grade=prev['grades']['dl'],span=reading['prelaunch']))
        measured=measure(args)
        assert measured['entry_sha']==prev['entry_sha'] and measured['original_dl']==args['dl']
        if not measured['handoff']:
            scope.save_once(path,dict(prediction=prev,route='earlier_segment_not_proven',stamp=stamp))
            continue
        packet=dict(previous=prev,proof=measured['handoff'],replacement_band=measured['pt']['evidence']['band'])
        pending.append((path,dict(market=row['dataset'],baseline=packet)))

    def process(part):
        if not part:return
        with subprocess.Popen([sys.executable,'-I','-B',str(Path(__file__)),'worker'],
             stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True) as child:
            try:
                for path,request in part:
                    child.stdin.write(json.dumps(request,ensure_ascii=False,allow_nan=False)+'\n')
                    child.stdin.flush()
                    answer=child.stdout.readline()
                    if not answer:raise ValueError('No reply from the real-bands worker')
                    scope.save_once(path,dict(stamp=stamp,proof=request['baseline']['proof'],**json.loads(answer)))
            finally:
                child.stdin.close()
            assert child.wait(timeout=25)==0
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(process,(pending[i::2] for i in range(2))))
    print(role,len(cases),'actual PT window interventions',len(pending),flush=True)


if __name__=='__main__':
    if sys.argv[1]=='worker':
        with patch.object(core,'fixed_case',experiment):
            core.worker()
    else:
        driver(sys.argv[1])
