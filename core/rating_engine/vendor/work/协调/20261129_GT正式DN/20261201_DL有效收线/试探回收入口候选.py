"""Replay a failed local price test and the first confirmed recovery."""
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from pathlib import Path
import sys

from 未获成交的试探回收 import HERE, observe, read
from 收线的结构归属 import points, runtime

for part in ('20261201_DL短窗上界','20261201_DL时序归属'):
    sys.path.insert(0,str(HERE.parent/part))
import 双破位新段接入 as previous

BASE=previous.base
LOCK=HERE/'试探回收入口冻结.json'
PRECHECK=HERE/'试探回收全补证预检.json'
ARM='opened_beyond_and_failed'


def seal():
    assert read(previous.LOCK)==previous.seal()
    files=(Path(__file__).resolve(),HERE/'未获成交的试探回收.py',PRECHECK,
           HERE/'末根轻越界人工冻结.json',HERE/'末根轻越界原行情冷算.json',previous.LOCK)
    return {str(p):sha256(p.read_bytes()).hexdigest() for p in files}


def apply(worker,chart,state):
    old=state['prediction']
    at,side,_=points(old)
    proof=observe(chart['bars'],at,side).get(ARM)
    if proof is None:
        return None
    target=proof['at'],proof['side']
    menu=worker.ty.engine.menu(chart)
    if target not in {tuple(x[:2]) for x in menu['coords']}:
        return None
    raw=worker.deps.at(worker.ty.bank,chart,menu,target)
    from 未完成外沿试探的研究入口 import grade_at,saved_heads
    grade,trace=grade_at(chart['bars'],target[1],raw['grades']['dl'],saved_heads())
    rated=raw if raw['grades']['dl']==grade else worker.deps.at(worker.ty.bank,chart,menu,target,grade)
    result=worker.rate(chart,worker.ty.sf.rate(chart,rated))
    p=result['prediction']
    assert points(p)[:2]==target and points(p)==points(rated)
    assert p['entry_sha']==worker.deps.digest(worker.deps.Context.freeze(chart,*target).dataset)
    if old['group']!=p['group']:
        return None
    return dict(output=result,proof=proof|dict(grade_source=trace))


def warm(chart,state):
    w=runtime()
    with w.deps.threadpool_limits(limits=1):
        return apply(w,chart,state)


def cold(chart):
    w=runtime()
    previous_state=previous.cold(chart)
    with w.deps.threadpool_limits(limits=1):
        move=apply(w,chart,previous_state['result'])
    return dict(sha=previous_state['sha'],before=previous_state['result'],
                after=move['output'] if move else previous_state['result'],change=move)


def strict(p,r):
    x,y,_=points(p)
    return len(r[0])==1 and x+1 in r[0] and y==r[1] and p['grades']['dl']==r[2]


def supplement():
    cases=read(HERE/'末根轻越界裸图输入.json')
    previous_state={x['input_sha']:x for x in read(HERE/'末根轻越界原行情冷算.json')['result']}
    matched=(x for x in read(PRECHECK)['studies'] if x['role']=='first-outside-source' and ARM in x['events'])
    targets={x['id'] for x in matched}
    assert targets
    changed=[(x['prefix']['sha256'],x['prefix']['dataset']) for x in cases if x['prefix']['sha256'] in targets]
    with ProcessPoolExecutor(min(len(changed),5)) as pool:
        raw=list(pool.map(cold,(chart for _,chart in changed)))
    outputs={k:v for (k,_),v in zip(changed,raw,strict=True)}
    hits={'n':0,'before':0,'after':0,'gain':0,'loss':0}
    for key,r in previous_state.items():
        ref=r['reference']
        p=r['prior']
        if len(ref[0])!=1:
            continue
        hits['n']+=1
        if key in outputs:
            assert outputs[key]['sha']==key and outputs[key]['before']['prediction']==p
        q=outputs[key]['after']['prediction'] if key in outputs else p
        a,b=strict(p,ref),strict(q,ref)
        hits['before']+=a
        hits['after']+=b
        hits['gain']+=b and not a
        hits['loss']+=a and not b
    previous.save(HERE/'试探回收补证冷算.json',dict(scores=hits,outputs=outputs))
    print(hits,flush=True)
    for v in outputs.values():
        print('changed',v['change'] is not None, points(v['after']['prediction'])[:2],
              v['after']['prediction']['grades']['dl'],flush=True)


def official(role):
    if role=='validation':
        assert read(HERE/'development-试探回收验收.json')['passed']
        x=read(HERE/'试探回收补证冷算.json')['scores']
        assert not x['loss'] and x['gain']
    rows,state=BASE.accepted(role)
    assert not read(previous.HERE/(role+'-双破位新段验收.json'))['changes']
    with ProcessPoolExecutor(6) as pool:
        results=pool.map(warm,(r['dataset'] for r in rows),(state[r['id']] for r in rows),chunksize=4)
        moves={r['id']:v for r,v in zip(rows,results,strict=True) if v}
    scores=BASE.scope_score(rows,state,state|{k:v['output'] for k,v in moves.items()})
    passed=not any(v['losses'] for v in scores.values())
    work=[r for r in rows if r['id'] in moves]
    if work:
        with ProcessPoolExecutor(min(len(work),6)) as pool:
            outputs=pool.map(cold,(r['dataset'] for r in work))
            for row,r in zip(work,outputs,strict=True):
                expected=moves[row['id']]
                assert r['sha']==row['input_sha']
                assert all(expected['output'][k]==r['after'][k] for k in BASE.PUBLIC)
                assert expected['proof']==r['change']['proof']
    if role=='validation':
        for v in scores.values():
            v['gain_count']=len(v.pop('gains'))
            v['loss_count']=len(v.pop('losses'))
    previous.save(HERE/(role+'-试探回收验收.json'),dict(passed=passed,changes=len(moves),scores=scores,
                   frozen_recomputed=len(work)))
    print(role, len(moves), scores['all']['before']['dl_hit'], scores['all']['after']['dl_hit'], passed,flush=True)


if __name__=='__main__':
    mode=sys.argv[1]
    if mode=='lock':
        n=read(PRECHECK)['counts']
        assert n[f'first-outside-source/{ARM}/gain'] and not any(k.endswith(f'/{ARM}/loss') for k in n)
        previous.save(LOCK,seal())
    else:
        assert read(LOCK)==seal()
        if mode=='supplement':
            supplement()
        else:
            assert mode in ('development','validation')
            official(mode)
