"""Select the first locally confirmed close through the pre-return excursion."""
from concurrent.futures import ProcessPoolExecutor
from collections import Counter
from hashlib import sha256
from pathlib import Path
import sys

from 重过原边候选 import BASE, HERE, SAVE, upstream, read
from 远端重启局部窗口 import outer, fresh

ARM='independent_window'
PROOF=HERE/'回摆远端双因素预检.json'
LOCK=HERE/'穿远端候选冻结.json'


def spec():
    assert read(upstream.LOCK)==upstream.definitions()
    paths=(Path(__file__).resolve(),HERE/'远端重启局部窗口.py',HERE/'原边重新收穿.py',
           HERE/'重过原边新图裸图输入.json',HERE/'重过原边新图人工冻结.json',PROOF,upstream.LOCK)
    return {str(p):sha256(p.read_bytes()).hexdigest() for p in paths}


def warm(chart,baseline):
    old=baseline['prediction']
    at,side,_=BASE.points(old)
    if not outer(chart['bars'],(at,side),arm=ARM):
        return None
    w=upstream.clock.runtime()
    with w.deps.threadpool_limits(limits=1):
        menu=w.ty.engine.menu(chart)
        points={tuple(v[:2]) for v in menu['coords']}
        proof=outer(chart['bars'],(at,side),points,arm=ARM)
        if not proof:
            return None
        target=proof['at'],proof['side']
        rating=w.deps.at(w.ty.bank,chart,menu,target)
        rated=w.rate(chart,w.ty.sf.rate(chart,rating))
        fresh_point=BASE.points(rated['prediction'])
        assert fresh_point[:2]==target
        assert fresh_point[2]==w.deps.digest(w.deps.Context.freeze(chart,*target).dataset)
    return dict(proof=proof,output=rated)


def cold(chart):
    old=upstream.check(chart,False)
    before=old['after']
    delta=warm(chart,before)
    return dict(before=before,after=delta['output'] if delta else before,change=delta,sha=old['sha'])


def supplementary(row):
    chart=row['chart']
    scored=cold(chart)
    w=upstream.clock.runtime()
    labels=[]
    for at,side,_,grade in row['refs']:
        labels.append((at,side,w.deps.digest(w.deps.Context.freeze(chart,at,side).dataset),grade))
    return scored,labels


def supplement():
    cases=list(fresh())
    count=Counter()
    details=[]
    with ProcessPoolExecutor(len(cases)) as pool:
        results=pool.map(supplementary,cases)
        for row,(out,refs) in zip(cases,results,strict=True):
            scores={}
            for key in ('before','after'):
                p=out[key]['prediction']
                scores[key]=(*BASE.points(p),p['grades']['dl'])
            count['n']+=1
            a,b=(scores[k] for k in ('before','after'))
            if len(refs)==1:
                count['scored']+=1
                count['before']+=a in refs
                count['after']+=b in refs
                count['gain']+=b in refs and a not in refs
                count['loss']+=a in refs and b not in refs
            proof=out['change']['proof'] if out['change'] else None
            details.append(dict(symbol=row['chart']['symbol'],ref=refs,scores=scores,proof=proof,
                                source=out['sha']))
            print(row['chart']['symbol'],a[:2],a[-1],b[:2],b[-1],flush=True)
    SAVE(HERE/'穿远端收线补证冷算.json',dict(tally=dict(count),rows=details))
    print(dict(count),flush=True)


def official(role):
    if role=='validation':
        train=read(HERE/'development-穿远端验收.json')
        aux=read(HERE/'穿远端收线补证冷算.json')['tally']
        assert train['accepted'] and aux['gain']>0 and not aux['loss']
    rows,state=BASE.accepted(role)
    assert not read(upstream.HERE/(role+'-同段支撑已起验收.json'))['changes']
    with ProcessPoolExecutor(6) as pool:
        work=pool.map(warm,(r['dataset'] for r in rows),(state[r['id']] for r in rows),chunksize=4)
        moved={r['id']:v for r,v in zip(rows,work,strict=True) if v}
    updated=state|{k:v['output'] for k,v in moved.items()}
    scored=BASE.scope_score(rows,state,updated)
    accepted=not any(x['losses'] for x in scored.values())
    checks=[r for r in rows if r['id'] in moved]
    if checks:
        with ProcessPoolExecutor(min(6,len(checks))) as pool:
            results=pool.map(cold,(row['dataset'] for row in checks))
            for row,new in zip(checks,results,strict=True):
                v=moved[row['id']]
                assert new['sha']==row['input_sha'] and new['change']['proof']==v['proof']
                assert all(new['after'][f]==v['output'][f] for f in BASE.PUBLIC)
    if role=='validation':
        for scope in scored.values():
            scope['gain_count']=len(scope.pop('gains'))
            scope['loss_count']=len(scope.pop('losses'))
    SAVE(HERE/(role+'-穿远端验收.json'),dict(accepted=accepted,score=scored,changes=len(moved),
                                            cold_verifications=len(checks)))
    x=scored['all']
    print(role,accepted,len(moved),x['before']['dl_hit'],x['after']['dl_hit'],flush=True)


if __name__=='__main__':
    mode=sys.argv[1]
    if mode=='lock':
        counts=read(PROOF)['counts']
        assert counts[f'new-source/{ARM}/gain'] and not any(f'/{ARM}/loss' in k and v for k,v in counts.items())
        SAVE(LOCK,spec())
    else:
        assert read(LOCK)==spec()
        if mode=='supplement':
            supplement()
        else:
            assert mode in ('development','validation')
            official(mode)
