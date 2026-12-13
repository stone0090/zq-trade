"""Add a provably new short segment after the accepted quote was abandoned."""
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from pathlib import Path
from sys import argv

import 短窗上界接入 as prior
from 外沿破后重过旧价 import witness

HERE=prior.HERE
LOCK=HERE/'独立破位后的新段冻结.json'
PRE=HERE/'真换层后来同价预检.json'


def seal():
    assert prior.read(prior.LOCK)==prior.files()
    deps=(Path(__file__).resolve(),prior.LOCK,PRE,
          HERE/'外沿破后重过旧价.py',HERE/'短窗源外人工冻结.json',
          HERE/'短窗源外冷算验收.json')
    return {str(p):sha256(p.read_bytes()).hexdigest() for p in deps}


def active(w,chart,before):
    p=before['prediction']
    if p['grades']['dl']!='S':
        return None
    a,s,h=prior.points(p)
    bars=chart['bars'][:a+1]
    end=a-int(prior.measure_entry(bars,s)['proposal_bars'])
    proof=witness(bars,end).get('whole_not_revisited')
    if not proof:
        return None
    value=prior.apply(w,chart,before,proof)
    q=value['output']['prediction']
    assert prior.points(q)==(a,s,h) and q['grades']['dl']=='C'
    return value


def warm(market,p):
    w=prior.runtime()
    with w.deps.threadpool_limits(limits=1):
        return active(w,market,p)


def cold(chart):
    first=prior.cold(chart)
    w=prior.runtime()
    with w.deps.threadpool_limits(limits=1):
        change=active(w,chart,first['output'])
    return dict(input_sha=first['sha'],baseline=first['before'],after_layer=first['output'],
                result=change['output'] if change else first['output'],change=change)


def candidate_rows(role):
    rows,state=prior.accepted(role)
    before=prior.read(HERE/(role+'-短窗上界验收.json'))['moves']
    assert not before
    return rows,state


def official(role):
    roster,history=candidate_rows(role)
    with ProcessPoolExecutor(6) as ex:
        tasks=ex.map(warm,(r['dataset'] for r in roster),(history[r['id']] for r in roster),chunksize=4)
        out={r['id']:v for r,v in zip(roster,tasks,strict=True) if v}
    score=prior.scope_score(roster,history,history|{k:r['output'] for k,r in out.items()})
    prior.save(role+'-独立破位新段验收.json',dict(score=score,changes=out))
    v=score['all']
    print(role,v['before']['dl_hit'],v['after']['dl_hit'],len(v['gains']),len(v['losses']),flush=True)


def supplement():
    manual=prior.read(HERE/'短窗源外人工冻结.json')['refs']
    rows=prior.read(HERE/'短窗源外裸图输入.json')
    active={x['id'] for x in prior.read(PRE)['cases'] if x['role']=='new-physical-comp'
            and 'whole_not_revisited' in x['proofs']}
    data=[q for q in rows if q['prefix']['sha256'] in active]
    with ProcessPoolExecutor(min(len(data),6)) as pool:
        outputs=list(pool.map(cold,(r['full'] for r in data)))
    for r,z in zip(data,outputs,strict=True):
        k=r['prefix']['sha256']
        a,b=z['after_layer']['prediction'],z['result']['prediction']
        assert prior.points(a)==prior.points(b)==(r['at'],r['side'],k)
        assert a['grades']['dl']=='S' and b['grades']['dl']==manual[k]=='C' and z['change']
    prior.save('独立破位源外冷算.json',outputs)
    print('完整行情的新证据净增',len(outputs),flush=True)


def confirm():
    selected=[]
    for role in ('development','validation'):
        rows,_=candidate_rows(role)
        d=prior.read(HERE/(role+'-独立破位新段验收.json'))['changes']
        selected.extend((r,d[r['id']]) for r in rows if r['id'] in d)
    if selected:
        with ProcessPoolExecutor(min(len(selected),6)) as pool:
            results=list(pool.map(cold,(r['dataset'] for r,_ in selected)))
        for (r,warm_record),raw in zip(selected,results,strict=True):
            assert raw['input_sha']==r['input_sha']
            assert all(warm_record['output'][k]==raw['result'][k] for k in prior.PUBLIC)
            assert warm_record['proof']==raw['change']['proof']
        prior.save('独立破位固定变化冷算.json',results)
    print('固定变化完整重算',len(selected),flush=True)


if __name__=='__main__':
    job=argv[1]
    if job=='lock':
        n=prior.read(PRE)['counts']
        assert n['new-physical-comp/whole_not_revisited/gain']
        assert not n.get('development/whole_not_revisited/loss')
        prior.save(LOCK.name,seal())
    else:
        assert prior.read(LOCK)==seal()
        if job=='supplement':
            supplement()
        elif job=='confirm':
            confirm()
        else:
            assert job in ('development','validation')
            official(job)
