"""Transfer the independently tested A/B policy to released short entries."""
from importlib.util import spec_from_file_location,module_from_spec
from pathlib import Path
import json
import subprocess
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parent
CONTROL=ROOT.parent/'固定入口试验.py'
SPEC=spec_from_file_location('fixed_release_entry',CONTROL)
core=module_from_spec(SPEC)
SPEC.loader.exec_module(core)


def short_case(req,deps,bank):
    from scripts.v3_benchmark.modular_v5.pt_signed_runtime import review as signed_review
    from scripts.v3_benchmark.modular_v5.pt_signed_input import SignedPTInputProducer
    from scripts.v3_benchmark.modular_v5.facts import plain

    ds=req['market']
    old=req['baseline']
    point=(old['bar'],old['direction'])
    if old['grades']['dl']!='S' or point[1]!='short':
        return dict(prediction=old,proof=[],route='short_policy_inactive')
    assert deps.digest(deps.Context.freeze(ds,*point).dataset)==old['entry_sha']
    menu=bank.engine.menu(ds)
    control=deps.at(bank,ds,menu,point,'S')
    if control!=old:
        return dict(prediction=old,proof=[],route='released_control_differs',control=control)

    m=deps.membership
    outer=m.outer_clock.predict
    producer=SignedPTInputProducer()
    traces=[]

    def scope(snap,bundle):
        old_review=m.pt_return_retest.review

        def review(dataset,at,side,grades,head,stop_heads,*args,**kwargs):
            assert (at,side)==point and deps.digest(deps.Context.freeze(dataset,at,side).dataset)==old['entry_sha']
            before,trace=old_review(dataset,at,side,grades,head,stop_heads,*args,**kwargs)
            if before['pt'] not in ('A','B'):
                return before,trace
            # Directional normalization of the short PT measurements is local
            # to the existing grade policy. DL and all shared proof inputs stay held.
            after,proof=signed_review(dataset,at,side,before,head,stop_heads,producer,
                                      enabled=True,band_mode='candidate',close_tolerance=0)
            if proof.get('normalization') is not None:
                traces.append(dict(before=before['pt'],after=after['pt'],proof=proof['normalization'],
                                   b_probability=proof.get('prob')))
            return after,proof if traces else trace

        with patch.object(m.pt_return_retest,'review',review):
            return outer(snap,bundle)

    with patch.object(m.outer_clock,'predict',scope):
        result=deps.at(bank,ds,menu,point,'S')
    assert all(result[k]==old[k] for k in ('bar','direction','entry_sha'))
    assert all(result['grades'][d]==old['grades'][d] for d in ('dl','lk'))
    assert traces or result==old
    return plain(dict(prediction=result,proof=traces,route='measured'))


def run(role):
    guard=core.load('frozen_scope_for_short_trial',core.NIGHT/'55_旧库固定分母与DL逐例锁.py')
    scope=guard.scope
    rows=scope.load_split(role)
    code=ROOT/'试验.py'
    stamp=dict(implementation=scope.sha(code),bridge=scope.sha(CONTROL),scope=scope.sha(scope.ACTIVE))
    directory=ROOT/role
    directory.mkdir(exist_ok=True)
    with subprocess.Popen([sys.executable,'-I','-B',str(code),'worker'],stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE,text=True) as process:
        try:
            for row in rows:
                f=directory/(row['id']+'.json')
                sig=scope.scope.digest(row['dataset'])
                if not f.exists():
                    payload=dict(market=row['dataset'],baseline=row['published'])
                    process.stdin.write(json.dumps(payload,ensure_ascii=False,allow_nan=False)+'\n')
                    process.stdin.flush()
                    line=process.stdout.readline()
                    if not line:
                        raise ValueError('Signed PT worker stopped')
                    scope.save_once(f,dict(version=stamp,input_sha=sig,**json.loads(line)))
                actual=scope.read(f)
                assert actual['version']==stamp and actual['input_sha']==sig
        finally:
            process.stdin.close()
        assert process.wait(timeout=25)==0
    print(role,len(rows),flush=True)


if __name__=='__main__':
    if sys.argv[1]=='worker':
        with patch.object(core,'fixed_case',short_case):
            core.worker()
    else:
        run(sys.argv[1])
