"""Isolate the representative price inside the release's real PT grading path."""
from core.rating_engine.paths import REPO_ROOT
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import subprocess
import sys
from statistics import median
from unittest.mock import patch

ROOT=Path(__file__).resolve().parent
NIGHT=ROOT.parent
THIS=Path(__file__)
REPO=REPO_ROOT
HIST=NIGHT.parent/'模块化研究/PT与LK_正式基线单因素'
sys.path[:0]=[str(REPO),str(REPO/'scripts/v3_benchmark'),str(HIST),str(ROOT),str(NIGHT/'PT技术验证')]


def load(name,path):
    spec=spec_from_file_location(name,path)
    m=module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def fixed_case(req, deps, bank):
    from scripts.v3_benchmark.modular_v5 import pt_policy, pt_witness_binding as binding
    from scripts.v3_benchmark.modular_v5.facts import plain
    from v5_band_diagnostic import auto_band
    from v3_entry_events import measure_entry
    import numpy as np
    from 代表价 import choose
    from pt_full_body_departure import measure

    ds=req['market']
    old=req['baseline']
    point=(old['bar'],old['direction'])
    assert deps.digest(deps.Context.freeze(ds,*point).dataset)==old['entry_sha']
    if old['grades']['dl']!='S' or point[1]!='long':
        return dict(prediction=old,proof=[],route='formal_PT_review_inactive')
    menu=bank.engine.menu(ds)
    control=deps.at(bank,ds,menu,point,old['grades']['dl'])
    if control!=old:
        return dict(prediction=old,proof=[],route='released_control_differs',control=control)
    membership=deps.membership
    outer=membership.outer_clock.predict
    evidence=pt_policy.evidence
    prepare=binding.reaction_prepare
    receipts=[]

    def scope(snap,bundle):
        evaluate=membership.pt_return_retest.review

        def review(data,k,side,grades,head,*args,**kwargs):
            assert (k,side)==point and deps.digest(deps.Context.freeze(data,k,side).dataset)==old['entry_sha']
            if grades['pt'] not in ('A','B'):
                return evaluate(data,k,side,grades,head,*args,**kwargs)
            state={}
            selector=head['selector']

            def record_pool(dataset,key,parent=None,wick=False):
                pair=prepare(dataset,key,parent=parent,wick=wick)
                if pair is None or parent is None:
                    return pair
                options,unit=pair
                left,right=parent
                frozen=data['bars'][:k+1]
                launch=k+1-int(measure_entry(frozen,side)['proposal_bars'])
                pre_end=min(right,launch-1)
                if pre_end-left<6:
                    return pair
                rows=frozen[left:pre_end+1]
                measure_end=min(right,k-1)
                low,high=auto_band(frozen[left:measure_end+1])
                features=[o['x'] for o in options]
                costs=selector.predict(features)
                incumbent=int(np.argsort(costs)[0])
                selected,decision=choose(options,costs,incumbent,rows,(high-low)/2,
                                         max(median(q['High']-q['Low'] for q in rows[-64:]),1e-10),measure)
                if decision and decision['old_center']!=decision['selected_center']:
                    state.update(matrix=features,index=selected,decision=decision)
                return pair

            class PTSelector:
                def predict(self,matrix):
                    import numpy as np
                    scores=np.asarray(selector.predict(matrix))
                    if 'index' not in state or not np.array_equal(matrix,state['matrix']):
                        return scores
                    ranked=scores.copy()
                    ranked[state['index']]=scores.min()-1.
                    return ranked

            chooser=PTSelector()

            def graded(pair,rank):
                out=evidence(pair,rank)
                if rank is chooser:
                    out[-1]=evidence(pair,selector)[-1]
                return out

            with patch.object(binding,'reaction_prepare',record_pool),patch.object(pt_policy,'evidence',graded):
                after,trace=evaluate(data,k,side,grades,{**head,'selector':chooser},*args,**kwargs)
            if state:
                actually=trace['PT_object_binding']['selected_band']
                assert abs(sum(actually)/2-state['decision']['selected_center'])<1e-7
                receipts.append(dict(**state['decision'],PT=after['pt']))
            return after,trace

        with patch.object(membership.pt_return_retest,'review',review):
            return outer(snap,bundle)

    with patch.object(membership.outer_clock,'predict',scope):
        result=deps.at(bank,ds,menu,point,old['grades']['dl'])
    assert all(result[k]==old[k] for k in ('bar','direction','entry_sha'))
    assert all(result['grades'][d]==old['grades'][d] for d in ('dl','lk'))
    assert receipts or result==old
    return plain(dict(prediction=result,proof=receipts,route='measured'))


def worker():
    import os
    deps=load('sealed_dependencies',HIST/'正式入口无改动核验.py')
    pub=deps.WORKER/'发布封存.json'
    from core.rating_engine.legacy_releases import RELEASE_173_SHA as RELEASE_SHA
    assert deps.checksum(pub)==RELEASE_SHA
    manifest=deps.load(pub)
    allowed={Path(key).resolve():value for key,value in manifest['files'].items()}
    assert all(deps.checksum(file)==value for file,value in allowed.items())
    protected_extensions={'.json','.jsonl','.csv','.tsv','.db','.sqlite','.sqlite3','.joblib','.pkl','.npy','.npz'}
    def audit(event,args):
        if event in ('socket.connect','subprocess.Popen','os.system','sqlite3.connect'):
            raise ValueError('Offline PT worker reads frozen input and pinned release artifacts')
        if event=='open' and isinstance(args[0],(str,bytes,os.PathLike)):
            path=Path(os.fsdecode(args[0])).resolve()
            if path.suffix in protected_extensions and path not in allowed:
                raise ValueError('Unexpected data dependency '+path.name)
    sys.addaudithook(audit)
    with deps.threadpool_limits(limits=1):
        bank=deps.MarketRuntime(manifest['banks']).engine
        for line in sys.stdin:
            req=json.loads(line)
            assert set(req)=={'market','baseline'}
            output=fixed_case(req,deps,bank)
            print(json.dumps(output,ensure_ascii=False,allow_nan=False),flush=True)


def score_phase(role, count=None):
    guard=load('frozen_research_protection',NIGHT/'55_旧库固定分母与DL逐例锁.py')
    scope=guard.scope
    rows=scope.load_split(role)
    stamp=dict(implementation=scope.sha(THIS),selector=scope.sha(ROOT/'代表价.py'),
               reactions=scope.sha(NIGHT/'PT技术验证/pt_full_body_departure.py'),
               scope=scope.sha(scope.ACTIVE))
    target=ROOT/role
    target.mkdir(exist_ok=True)
    rows=rows[:count] if count else rows
    pending=[r for r in rows if not (target/(r['id']+'.json')).exists()]

    def run(part):
        if not part:return
        with subprocess.Popen([sys.executable,'-I','-B',str(THIS),'worker'],stdin=subprocess.PIPE,
                              stdout=subprocess.PIPE,text=True) as proc:
            try:
                for row in part:
                    req=dict(market=row['dataset'],baseline=row['published'])
                    proc.stdin.write(json.dumps(req,ensure_ascii=False,allow_nan=False)+'\n')
                    proc.stdin.flush()
                    ack=proc.stdout.readline()
                    if not ack:
                        raise RuntimeError('Offline PT worker ended before producing the next receipt')
                    scope.save_once(target/(row['id']+'.json'),dict(
                        version=stamp,input_sha=scope.scope.digest(row['dataset']),**json.loads(ack)))
            finally:
                proc.stdin.close()
            assert proc.wait(timeout=20)==0

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(run,(pending[i::4] for i in range(4))))
    for row in rows:
        ack=scope.read(target/(row['id']+'.json'))
        assert ack['version']==stamp and ack['input_sha']==scope.scope.digest(row['dataset'])
    print(role,len(rows),flush=True)


if __name__=='__main__':
    if sys.argv[1]=='worker':
        worker()
    else:
        score_phase(sys.argv[1],int(sys.argv[2]) if len(sys.argv)>2 else None)
