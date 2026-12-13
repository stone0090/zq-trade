"""Replay an old-range exit followed by a second failure through the frozen DL path."""
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import sys

from 前段占据再破位 import HERE, evidence
import 独立破位后的新段接入 as previous

base=previous.prior
LOCK=HERE/'双破位新段候选冻结.json'


def save(path,body):
    encoded=json.dumps(body,ensure_ascii=False,allow_nan=False,indent=2)
    with path.open('x') as f:
        f.write(encoded+'\n')


def seal():
    assert base.read(previous.LOCK)==previous.seal()
    paths=[Path(__file__).resolve(),previous.LOCK, HERE/'连续两次远端破位.py',
           HERE/'前段占据再破位.py', HERE/'前段实际占据再破位预检.json',
           HERE/'同价异序原行情冷算.json',HERE/'同价异序人工冻结.json']
    return {str(p):sha256(p.read_bytes()).hexdigest() for p in paths}


def active(w,chart,state):
    prediction=state['prediction']
    if prediction['grades']['dl']!='S':
        return None
    at,side,_=base.points(prediction)
    bars=chart['bars'][:at+1]
    end=at-int(base.measure_entry(bars,side)['proposal_bars'])
    proof=evidence(bars,end,side)
    if proof is None:
        return None
    changed=base.apply(w,chart,state,proof)
    assert base.points(changed['output']['prediction'])==base.points(prediction)
    assert changed['output']['prediction']['grades']['dl']=='C'
    changed['output']['basis']['dl_reason']='原范围的实体成交在旧价区运行，之后两次实质下破且中间未收回旧成交中心，前段根数不计入本次整理。'
    return changed


def cold(chart):
    states=previous.cold(chart)
    w=base.runtime()
    prior=states['result']
    with w.deps.threadpool_limits(limits=1):
        new=active(w,chart,prior)
    return dict(sha=states['input_sha'],prior=prior,result=new['output'] if new else prior,change=new)


def warm(market,output):
    w=base.runtime()
    with w.deps.threadpool_limits(limits=1):
        return active(w,market,output)


def supplement():
    ref=base.read(HERE/'同价异序人工冻结.json')
    src=HERE/'同价异序裸图输入.json'
    assert ref['input_sha']==sha256(src.read_bytes()).hexdigest()
    rows=base.read(src)
    with ProcessPoolExecutor(6) as pool:
        outputs=list(pool.map(cold,(r['full'] for r in rows)))
    scores={'n':0,'prior':0,'current':0,'gains':0,'losses':0}
    for r,out in zip(rows,outputs,strict=True):
        sha=r['prefix']['sha256']
        truth=ref['reference_targets'][sha]
        if truth is None:
            continue
        point=(r['at'],r['side'],sha)
        a,b=[out[k]['prediction'] for k in ('prior','result')]
        old=base.points(a)==point and a['grades']['dl']==truth
        new=base.points(b)==point and b['grades']['dl']==truth
        scores['n']+=1
        scores['prior']+=old
        scores['current']+=new
        scores['gains']+=new and not old
        scores['losses']+=old and not new
    save(HERE/'双破位同价补证冷算.json',dict(scores=scores,outputs=outputs))
    print(scores,flush=True)


def official(role):
    if role=='validation':
        assert base.read(HERE/'development-双破位新段验收.json')['accepted']
        s=base.read(HERE/'双破位同价补证冷算.json')['scores']
        assert not s['losses'] and s['gains']
    rows,state=previous.candidate_rows(role)
    p=base.read(previous.HERE/(role+'-独立破位新段验收.json'))
    assert not p['changes']
    with ProcessPoolExecutor(6) as pool:
        work=pool.map(warm,(r['dataset'] for r in rows),(state[r['id']] for r in rows),chunksize=4)
        changes={r['id']:v for r,v in zip(rows,work,strict=True) if v}
    score=base.scope_score(rows,state,state|{k:v['output'] for k,v in changes.items()})
    accepted=not score['all']['losses'] and not score['old']['losses']
    changed=[r for r in rows if r['id'] in changes]
    checks=[]
    if changed:
        with ProcessPoolExecutor(min(len(changed),6)) as pool:
            fresh=pool.map(cold,(r['dataset'] for r in changed))
            for r,out in zip(changed,fresh,strict=True):
                assert r['input_sha']==out['sha']
                w=changes[r['id']]
                assert all(w['output'][k]==out['result'][k] for k in base.PUBLIC)
                assert w['proof']==out['change']['proof'] and w['independent']==out['change']['independent']
                checks.append(out['sha'])
    if role=='validation':
        for v in score.values():
            v['gain_count']=len(v.pop('gains'))
            v['loss_count']=len(v.pop('losses'))
        save(HERE/(role+'-双破位新段验收.json'),dict(score=score,accepted=accepted,
             changes=len(changes),cold_checks=len(checks)))
    else:
        save(HERE/(role+'-双破位新段验收.json'),dict(score=score,accepted=accepted,
             changes=changes,cold_checks=checks))
    print(role,len(changes),score['all'],flush=True)


if __name__=='__main__':
    op=sys.argv[1]
    if op=='lock':
        n=base.read(HERE/'前段实际占据再破位预检.json')['counts']
        assert n['price-pair/gain'] and not n.get('development/loss') and not n.get('development/unscored')
        save(LOCK,seal())
    else:
        assert base.read(LOCK)==seal()
        if op=='supplement':
            supplement()
        else:
            assert op in ('development','validation')
            official(op)
