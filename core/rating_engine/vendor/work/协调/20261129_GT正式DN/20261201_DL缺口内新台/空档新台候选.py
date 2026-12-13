"""Re-run grade and gated downstream fields for a genuinely separate traded shelf."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from pathlib import Path
import sys

from 旧空档中的新成交 import BASE, CLOCK, HERE, accepted, argument, read, witness
from 重启短窗候选 import LOCK as PREVIOUS, SAVE, spec as upstream_seal, upstream, warm as old_warm
from 穿远端收线候选 import fresh

ARM='opposite_gap'
READY=HERE/'旧空档重新成交预检.json'
LOCK=HERE/'空档新台候选冻结.json'


def digest(p):
    return sha256(p.read_bytes()).hexdigest()


def spec():
    assert read(PREVIOUS)==upstream_seal()
    files=(Path(__file__).resolve(),HERE/'旧空档中的新成交.py',READY,PREVIOUS,
           CLOCK/'重启短窗已验评分.json',HERE/'空档取样冻结.json',
           HERE/'空档新台人工冻结.json',HERE/'空档新台裸图输入.json',HERE/'空档新台人工复核.md')
    return {str(p):digest(p) for p in files}


def fixed(chart,at,side,worker,raw=None):
    data,end,_=argument(chart,at,side)
    evidence=witness(data,end,side).get(ARM)
    if not evidence:
        return None
    menu=worker.ty.engine.menu(chart)
    if (at,side) not in {tuple(c[:2]) for c in menu['coords']}:
        return None
    rating=raw or worker.deps.at(worker.ty.bank,chart,menu,(at,side))
    if rating['grades']['dl']!='S':
        return None
    rated=worker.deps.at(worker.ty.bank,chart,menu,(at,side),'C')
    changed=worker.rate(chart,worker.ty.sf.rate(chart,rated))
    p=changed['prediction']
    assert BASE.points(p)==BASE.points(rating)
    assert p['grades']['dl']=='C'
    return dict(output=changed,proof=evidence)


def warm(chart,state):
    old=state['prediction']
    at,side,sha=BASE.points(old)
    if old['grades']['dl']!='S' or side not in ('short','long'):
        return None
    if ARM not in witness(*argument(chart,at,side)):
        return None
    worker=upstream.clock.runtime()
    with worker.deps.threadpool_limits(limits=1):
        out=fixed(chart,at,side,worker)
    if out:
        assert BASE.points(out['output']['prediction'])==(at,side,sha)
    return out


def cold(chart):
    receipt=upstream.check(chart,False)
    old=receipt['after']
    previous=old_warm(chart,old)
    prior=previous['output'] if previous else old
    delta=warm(chart,prior)
    return dict(before=prior,after=delta['output'] if delta else prior,delta=delta,sha=receipt['sha'])


def probe(request):
    chart=request['chart']
    out=cold(chart)
    worker=upstream.clock.runtime()
    at,side,grade=request['ref']
    reference=(at,side,worker.deps.digest(worker.deps.Context.freeze(chart,at,side).dataset),grade)
    base,after=(out[key]['prediction'] for key in ('before','after'))
    auto=[(*BASE.points(x),x['grades']['dl']) for x in (base,after)]
    if BASE.points(base)[:2]==(at,side):
        one,two=base,after
    else:
        with worker.deps.threadpool_limits(limits=1):
            menu=worker.ty.engine.menu(chart)
            if not any(tuple(q[:2])==(at,side) for q in menu['coords']):
                return dict(auto=auto,fixed=None,ref=reference,sha=out['sha'])
            one=worker.deps.at(worker.ty.bank,chart,menu,(at,side))
            altered=fixed(chart,at,side,worker,one)
            two=altered['output']['prediction'] if altered else one
    neutral=[(*BASE.points(x),x['grades']['dl']) for x in (one,two)]
    assert all(v[:3]==reference[:3] for v in neutral)
    return dict(auto=auto,fixed=neutral,ref=reference,sha=out['sha'])


def cases():
    manual=read(HERE/'空档新台人工冻结.json')
    source=HERE/'空档新台裸图输入.json'
    assert manual['source']==digest(source)==read(HERE/'空档取样冻结.json')['input_sha']
    assert manual['notes']==digest(HERE/'空档新台人工复核.md')
    for r in read(source):
        m=manual['references'][r['symbol']]
        yield dict(symbol=r['symbol'],scope='new',chart=r['full'],ref=(m['at'],m['side'],m['grade']))
    ready=read(READY)
    matched={r['symbol'] for r in ready['rows'] if r['role']=='clock-supplement' and
             r['prior']!='C' and ARM in r['witness']}
    for row in fresh():
        symbol=row['chart']['symbol']
        if symbol in matched:
            at,side,_,grade=row['refs'][0]
            yield dict(symbol=symbol,scope='design',chart=row['chart'],ref=(at,side,grade))


def supplement():
    data=list(cases())
    tallies=Counter()
    report=[]
    with ProcessPoolExecutor(len(data)) as pool:
        results=pool.map(probe,data)
        for req,row in zip(data,results,strict=True):
            scope=req['scope']
            report.append(dict(symbol=req['symbol'],scope=scope,**row))
            for mode in ('auto','fixed'):
                pair=row[mode]
                if pair is None:
                    continue
                key=scope+'/'+mode
                p,q=(s==row['ref'] for s in pair)
                tallies[key+'/n']+=1
                tallies[key+'/before']+=p
                tallies[key+'/after']+=q
                tallies[key+'/gain']+=q and not p
                tallies[key+'/loss']+=p and not q
            print(req['symbol'],row['ref'][:2],[(r[:2],r[-1]) for r in row['auto']],
                  [x[-1] for x in row['fixed']] if row['fixed'] else None,flush=True)
    SAVE(HERE/'空档新台补证冷算.json',dict(tally=dict(tallies),rows=report))
    print(dict(tallies),flush=True)


def cohort(role):
    if role=='validation':
        dev=read(HERE/'development-空档新台验收.json')
        aux=read(HERE/'空档新台补证冷算.json')['tally']
        assert dev['accepted'] and aux.get('design/auto/gain',0) and not any(
            key.endswith('/loss') and n for key,n in aux.items())
    rows,prior=accepted(role)
    with ProcessPoolExecutor(6) as pool:
        work=pool.map(warm,(r['dataset'] for r in rows),(prior[r['id']] for r in rows),chunksize=4)
        changes={r['id']:v for r,v in zip(rows,work,strict=True) if v}
    after=prior|{k:v['output'] for k,v in changes.items()}
    scored=BASE.scope_score(rows,prior,after)
    passed=not any(v['losses'] for v in scored.values())
    affected=[r for r in rows if r['id'] in changes]
    if affected:
        with ProcessPoolExecutor(min(6,len(affected))) as pool:
            result=pool.map(cold,(r['dataset'] for r in affected))
            for r,m in zip(affected,result,strict=True):
                expected=changes[r['id']]
                assert m['sha']==r['input_sha'] and m['delta']['proof']==expected['proof']
                assert all(m['after'][key]==expected['output'][key] for key in BASE.PUBLIC)
    if role=='validation':
        for v in scored.values():
            v['gain_count']=len(v.pop('gains'))
            v['loss_count']=len(v.pop('losses'))
    SAVE(HERE/(role+'-空档新台验收.json'),dict(accepted=passed,score=scored,changes=len(changes),
                                       cold_checks=len(affected)))
    x=scored['all']
    print(role,passed,len(changes),x['before']['dl_hit'],x['after']['dl_hit'],flush=True)


if __name__=='__main__':
    mode=sys.argv[1]
    if mode=='lock':
        n=read(READY)['counts']
        assert n[f'clock-supplement/{ARM}/gain'] and not any(
            f'/{ARM}/loss' in k and count for k,count in n.items())
        SAVE(LOCK,spec())
    else:
        assert read(LOCK)==spec()
        if mode=='supplement':
            supplement()
        else:
            assert mode in ('development','validation')
            cohort(mode)
