"""Capture the PT band actually used by the existing candidate, at a frozen entry."""
from concurrent.futures import ThreadPoolExecutor
from importlib.util import spec_from_file_location,module_from_spec
from pathlib import Path
import json
import subprocess
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parent
NIGHT=ROOT.parent
ORIGINAL=NIGHT/'PT整库验收'
short_path=ORIGINAL/'空头独立复核/试验.py'
spec=spec_from_file_location('prior_short_branch',short_path)
short=module_from_spec(spec)
spec.loader.exec_module(short)
core=short.core
base_long=core.fixed_case
sys.path.insert(0,str(ROOT))


def extract(req,deps,bank):
    from core import teacher_v3_runtime as runtime
    from scripts.v3_benchmark.modular_v5.facts import plain
    from v3_entry_events import measure_entry
    from pt_full_body_departure import measure
    from 价带证据 import bounded

    market=req['market']
    released=req['baseline']
    at,side=released['bar'],released['direction']
    measure_results=[]
    membership=deps.membership
    outer=membership.outer_clock.predict

    def assess(dataset,k,s,band,parent,prob):
        if not parent or not band:
            return
        context=deps.Context.freeze(dataset,k,s)
        if deps.digest(context.dataset)!=released['entry_sha']:
            raise AssertionError('PT measurements must use the published context')
        bars=context.dataset['bars']
        launch=k+1-int(measure_entry(bars,s)['proposal_bars'])
        reading=bounded(bars,parent,k,s,band,launch,measure)
        if reading:
            reading['old_probability_B']=prob
            measure_results.append(reading)

    def capture_outer(snap,bundle):
        real_review=membership.pt_return_retest.review

        def observe(dataset,k,s,grades,head,*args,**kw):
            result,trace=real_review(dataset,k,s,grades,head,*args,**kw)
            if s=='long':
                band=trace.get('PT_object_binding',{}).get('selected_band')
                if band:
                    ctx=deps.Context.freeze(dataset,k,s)
                    viewed=dict(dataset=ctx.dataset,sha256=deps.digest(ctx.dataset))
                    parent=runtime.select_structure(viewed,s)['main']
                    assess(dataset,k,s,band,parent,trace.get('prob'))
            else:
                proof=trace.get('normalization')
                if proof:
                    assess(dataset,k,s,proof['selected_band'],proof['parent_hypothesis'],trace.get('prob'))
            return result,trace

        with patch.object(membership.pt_return_retest,'review',observe):
            return outer(snap,bundle)

    with patch.object(membership.outer_clock,'predict',capture_outer):
        trial=short.short_case if side=='short' else base_long
        outcome=trial(req,deps,bank)
    reading=measure_results[-1] if measure_results else None
    if outcome['route']=='released_control_differs' or outcome['prediction']['grades']['pt'] not in ('A','B'):
        reading=None
    if reading and outcome['proof']:
        chosen=outcome['proof'][-1]
        if 'selected_center' in chosen:
            assert abs(sum(reading['band'])/2-chosen['selected_center'])<1e-7
        elif 'proof' in chosen:
            assert reading['band']==chosen['proof']['selected_band']
    return plain(dict(prediction=outcome['prediction'],reading=reading,route=outcome['route']))


def run(role,count=None):
    guard=core.load('sealed_training_scope',NIGHT/'55_旧库固定分母与DL逐例锁.py')
    scope=guard.scope
    rows=scope.load_split(role)
    if count:
        rows=rows[:count]
    stamp={p.name:scope.sha(p) for p in (Path(__file__), ROOT/'价带证据.py',
            ORIGINAL/'固定入口试验.py',short_path,NIGHT/'PT技术验证/pt_full_body_departure.py')}
    folder=ROOT/'行情事实'/role
    folder.mkdir(exist_ok=True,parents=True)
    pending=[q for q in rows if not (folder/(q['id']+'.json')).exists()]

    def batch(part):
        if not part:return
        with subprocess.Popen([sys.executable,'-I','-B',str(Path(__file__)),'worker'],
                              stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True) as process:
            try:
                for row in part:
                    market=row['dataset']
                    req=dict(market=market,baseline=row['published'])
                    process.stdin.write(json.dumps(req,ensure_ascii=False,allow_nan=False)+'\n')
                    process.stdin.flush()
                    line=process.stdout.readline()
                    if not line:raise RuntimeError('PT evidence worker stopped')
                    ack=json.loads(line)
                    prior=scope.read(ORIGINAL/'合并候选'/role/(row['id']+'.json'))
                    assert ack['prediction']==prior['prediction']
                    f=folder/(row['id']+'.json')
                    scope.save_once(f,dict(code=stamp,input_sha=scope.scope.digest(market),**ack))
            finally:
                process.stdin.close()
            assert process.wait(timeout=20)==0

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(batch,(pending[i::4] for i in range(4))))
    for row in rows:
        seen=scope.read(folder/(row['id']+'.json'))
        assert seen['code']==stamp and seen['input_sha']==scope.scope.digest(row['dataset'])
    print(role,len(rows),'frozen records',flush=True)


if __name__=='__main__':
    if sys.argv[1]=='worker':
        with patch.object(core,'fixed_case',extract):
            core.worker()
    else:
        run(sys.argv[1],int(sys.argv[2]) if len(sys.argv)>2 else None)
