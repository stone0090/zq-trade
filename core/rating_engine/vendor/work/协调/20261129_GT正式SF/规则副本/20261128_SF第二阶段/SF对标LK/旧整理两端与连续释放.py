"""Evaluate continuous release that traverses an already established balance."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
import runpy
import subprocess
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
TRAIN = ROOT / 'SF同入口续验/58条训练组SF同入口.json'
VALID = ROOT / 'SF同入口续验/15条已固定验证SF同入口.json'
ACTION = HERE / '持续运行是否已有反向摆动.py'
CONTINUOUS = HERE / '持续无反向摆动-训练验证.json'
RANK = HERE / '空头父窗排序单因素.py'
SPEC = HERE / '旧整理两端判据冻结.json'


def consume(bars, side, old_scope, wider_scope, continuous):
    """Require a closed run to traverse the established range before the launch."""
    if not continuous or not continuous['stable'] or not old_scope:
        return None
    a, b = continuous['run']
    cutoff = continuous['partitions'][-1]['at']
    left = old_scope[0]
    if wider_scope and wider_scope[0] <= left and wider_scope[1] >= cutoff:
        left = wider_scope[0]
    rows = bars[left:a]
    if len(rows) < 90:
        return None

    # Use the same signed OHLC representation for either direction. A typical
    # bar width admits a test of the far end, rather than an exact tick touch.
    sign = 1 if side == 'long' else -1
    low = 'Low' if side == 'long' else 'High'
    far = min(sign * row[low] for row in rows)
    near = float(np.quantile([sign * row['Close'] for row in rows],.92))
    unit = float(np.median([row['High']-row['Low'] for row in rows]))
    origin = sign * bars[a][low]
    destination = min(sign * bars[x['at']]['Close'] for x in continuous['partitions'])
    complete = bool(unit > 0 and near > far + 2*unit and origin <= far + unit and destination >= near)
    return dict(prior=[left,a-1], run=[a,b], last=cutoff, typical_bar=unit,
                far=far*sign, near=near*sign, origin=origin*sign, minimum_destination=destination*sign,
                from_far_side=bool(origin<=far+unit), through_near_side=bool(destination>=near),
                flags=[x['at'] for x in continuous['partitions']], consume=complete)


def worker():
    sys.argv[1:] = []
    sf = runpy.run_path(str(ROOT/'旧价层与箱内试位.py'))['Worker']().base
    deps = sf.deps
    funcs = runpy.run_path(str(ACTION))
    path = funcs['turn_path']()
    with deps.threadpool_limits(limits=1):
        for line in sys.stdin:
            q = json.loads(line)
            ds,p=q['market'],q['prediction']
            at,side,point_hash=sf.model.point(p)
            assert deps.digest(ds)==point_hash
            read,ranks,launch=sf.read(ds,p)
            view,menu=sf.capture(ds,p)
            assert launch==view['launch']
            observed=funcs['evidence'](ds['bars'],side,view,ranks,path)
            proof=consume(ds['bars'],side,view['observed'],q.get('extended'),observed)
            answer = dict(id=q['id'],point=p,view=view,read=read,observation=observed,proof=proof)
            if q.get('gate'):
                # Fixed-reference replay serves only the independent SF score.
                assert proof and proof['consume']
                from scripts.v3_benchmark.modular_v5.sf import assess
                ctx=deps.Context.freeze(ds,at,side)
                independent=assess(ctx,prior_release_verified=True,parent_consumed=proof['consume'])
                edits={d:p['grades'][d] for d in ('pt','lk')}
                control = deps.with_reference_letters(sf.model.bank,ds,menu,p,edits)
                assert control['effective'] and control['result']==p
                proposed=deps.with_reference_letters(sf.model.bank,ds,menu,p,{**edits,'sf':independent.grade})
                assert proposed['effective'] and sf.model.point(proposed['result'])==(at,side,point_hash)
                assert all(proposed['result']['grades'][d]==p['grades'][d] for d in ('dl','pt','lk'))
                assert [proposed['result']['grades'][d] for d in ('sf','ty','dn')]==['3rd','不适用','不适用']
                answer['gate']=proposed['result']
            print(json.dumps(answer,ensure_ascii=False,allow_nan=False),flush=True)


def probe(queue):
    if not queue:
        return []
    payload=''.join(json.dumps(q,ensure_ascii=False,allow_nan=False)+'\n' for q in queue)
    task=subprocess.run([sys.executable,'-I','-B',str(Path(__file__)),'worker'],input=payload,text=True,
                        capture_output=True,timeout=205)
    if task.returncode:
        raise RuntimeError(task.stderr[-4500:])
    out=list(map(json.loads,task.stdout.splitlines()))
    assert len(out)==len(queue)
    return out


def main():
    lab,setup,state,scope,_,_=runpy.run_path(str(ROOT/'完整父窗阶段验收.py'))['context']()
    part=sys.argv[1]
    assert part in ('development','validation')
    short_file=HERE/f'{part}-空头父窗排序试验.json'
    short=scope.read(short_file)['cases']
    rows=scope.read(TRAIN if part=='development' else VALID)['rows']
    published=scope.read(ROOT/'SF67-229逐例总验收.json')['rows']
    holdback=scope.read(HERE/'固定参考替换重复判定实际验收.json')
    advance=scope.read(CONTINUOUS)
    stamp=dict(producer=scope.sha(Path(__file__)),range_model=scope.sha(RANK),training=scope.sha(TRAIN),
               trained_anchors=scope.sha(CONTINUOUS),swing_checkpoint=scope.sha(ACTION),
               stable_fix=scope.sha(HERE/'固定参考替换重复判定实际验收.json'))
    if part=='validation':
        assert scope.read(SPEC)==stamp
    else:
        assert scope.sha(ACTION)==advance['params']['rule']
    retained, tests, gate_requests = {}, {}, {}
    for row in state['read_rows']():
        key=row['id']
        if key not in rows:
            continue
        assert row['role']==part
        r=rows[key]
        ref=r['reference']
        prediction=r['conditional'] if part=='development' else (
            r.get('evidence',{}).get('candidate') or published[key]['final'])
        grade=prediction['grades']['sf'] if part=='development' else r.get('candidate','不适用')
        if part=='validation' and key==holdback['result']['id']:
            prediction=holdback['result']['new']['result']
            grade=prediction['grades']['sf']
        retained[key]=dict(symbol=r['symbol'],reference=ref['reference'],before=grade,after=grade)
        if grade!='2nd':
            continue
        a,s,h=prediction['bar'],prediction['direction'],prediction['entry_sha']
        assert (a,s,h)==(ref['at'],ref['side'],ref['input_sha'])
        market=row['dataset']
        bars=market['bars'][:a+1]
        market={**market,'bars':bars,'cutoff':bars[-1]['time']}
        assert scope.scope.digest(market)==h
        wider=short.get(key,{}).get('rows',{}).get('fixed_reference',{}).get('shadow',{}).get('window')
        q=dict(id=key,market=market,prediction=prediction,extended=wider)
        if part=='development':
            observed=advance['rows'].get(key,{}).get('read')
            if not observed or not observed['stable']:
                continue
            view=r.get('evidence',{}).get('observation') or lab['archive'](row,state,setup['LK'].parent.parent,prediction)
            proof=consume(bars,s,view['observed'],wider,observed)
            retained[key]['scope_check']=proof
            if proof and proof['consume']:
                gate_requests[key]=dict(q,gate=True)
        else:
            tests[key]=q
    assert len(retained)==(58 if part=='development' else 15)
    if part=='development':
        gates=probe(list(gate_requests.values()))
        for receipt in gates:
            key=receipt['id']
            assert receipt['proof']==retained[key]['scope_check']
            retained[key].update(after=receipt['gate']['grades']['sf'],gate=receipt['gate'])
    else:
        jobs=list(tests.values())
        with ThreadPoolExecutor(max_workers=2) as pool:
            results=[receipt for arm in pool.map(probe,[jobs[::2],jobs[1::2]]) for receipt in arm]
        assert len(results)==len(jobs)
        for receipt in results:
            record=retained[receipt['id']]
            record['scope_check']=receipt['proof']
            if receipt['proof'] and receipt['proof']['consume']:
                record['after']='3rd'
    counts=Counter(n=len(retained))
    for r in retained.values():
        old,new=(r[field]==r['reference'] for field in ('before','after'))
        counts.update(before=old, after=new, gained=not old and new, lost=old and not new, changed=r['before']!=r['after'])
        if r['before']!=r['after']:
            print(r['symbol'],r['before'],r['after'],r['reference'],flush=True)
    print(part,dict(counts),flush=True)
    scope.save_once(HERE/f'{part}-旧整理两端实际验收.json',dict(stamp=stamp,counts=counts,rows=retained,
                                                                range_receipt=scope.sha(short_file)))
    if part=='development' and counts['gained'] and not counts['lost']:
        scope.save_once(SPEC,stamp)


if __name__=='__main__':
    worker() if sys.argv[1]=='worker' else main()
