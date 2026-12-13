"""Re-evaluate the first new gap close after a confirmed rail was reclaimed."""
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from pathlib import Path
import sys

from 原边重新收穿 import HERE, evidence, read
sys.path.insert(0,str(HERE.parent/'20261201_DL成交分段'))
from 成交分段候选 import BASE, SAVE, upstream

ARM='swing_open_outside'
PROOF=HERE/'原边重新收穿预检.json'
LOCK=HERE/'重过原边候选冻结.json'


def spec():
    assert read(upstream.LOCK)==upstream.definitions()
    paths=(Path(__file__).resolve(),HERE/'原边重新收穿.py',PROOF,upstream.LOCK)
    return {str(p):sha256(p.read_bytes()).hexdigest() for p in paths}


def warm(chart,baseline):
    old=baseline['prediction']
    at,side,_=BASE.points(old)
    # A new anchor must be identified solely from the frozen market input.
    first=evidence(chart['bars'],(at,side)).get(ARM)
    if not first:
        return None
    w=upstream.clock.runtime()
    with w.deps.threadpool_limits(limits=1):
        menu=w.ty.engine.menu(chart)
        available={tuple(v[:2]) for v in menu['coords']}
        proposal=evidence(chart['bars'],(at,side),available).get(ARM)
        if not proposal:
            return None
        target=proposal['at'],proposal['side']
        raw=w.deps.at(w.ty.bank,chart,menu,target)
        assessed=w.rate(chart,w.ty.sf.rate(chart,raw))
        prediction=assessed['prediction']
        assert BASE.points(prediction)==BASE.points(raw)
        assert BASE.points(prediction)[:2]==target
        assert prediction['entry_sha']==w.deps.digest(w.deps.Context.freeze(chart,*target).dataset)
    return dict(proof=proposal,output=assessed)


def cold(chart):
    prior=upstream.check(chart,False)
    old=prior['after']
    changed=warm(chart,old)
    return dict(before=old,after=changed['output'] if changed else old,change=changed,sha=prior['sha'])


def official(role):
    if role=='validation':
        dev=read(HERE/'development-重过原边验收.json')
        aux=read(HERE/'重过原边新图冷算.json')
        assert dev['accepted'] and aux['tally'].get('gain',0) and not aux['tally'].get('loss',0)
    rows,state=BASE.accepted(role)
    assert not read(upstream.HERE/(role+'-同段支撑已起验收.json'))['changes']
    with ProcessPoolExecutor(6) as pool:
        work=pool.map(warm,(r['dataset'] for r in rows),(state[r['id']] for r in rows),chunksize=4)
        moved={r['id']:v for r,v in zip(rows,work,strict=True) if v}
    updated=state|{k:v['output'] for k,v in moved.items()}
    scores=BASE.scope_score(rows,state,updated)
    accepted=not any(x['losses'] for x in scores.values())
    checks=[r for r in rows if r['id'] in moved]
    if checks:
        with ProcessPoolExecutor(min(6,len(checks))) as pool:
            results=pool.map(cold,(row['dataset'] for row in checks))
            for row,new in zip(checks,results,strict=True):
                k=row['id']
                v=moved[k]
                assert new['sha']==row['input_sha'] and new['change']['proof']==v['proof']
                assert all(new['after'][f]==v['output'][f] for f in BASE.PUBLIC)
                print('cold',role,BASE.points(new['before']['prediction'])[:2],
                      BASE.points(new['after']['prediction'])[:2],
                      new['before']['prediction']['grades']['dl'],new['after']['prediction']['grades']['dl'],
                      flush=True)
    for scope in scores.values():
        if role=='validation':
            scope['gain_count']=len(scope.pop('gains'))
            scope['loss_count']=len(scope.pop('losses'))
    SAVE(HERE/(role+'-重过原边验收.json'),dict(accepted=accepted,score=scores,changes=len(moved),
                                            cold_verifications=len(checks)))
    x=scores['all']
    print(role,accepted,len(moved),x['before']['dl_hit'],x['after']['dl_hit'],flush=True)


if __name__=='__main__':
    mode=sys.argv[1]
    if mode=='lock':
        counts=read(PROOF)['counts']
        assert counts[f'development/{ARM}/gain'] and not any(f'/{ARM}/loss' in k and v for k,v in counts.items())
        SAVE(LOCK,spec())
    else:
        assert read(LOCK)==spec()
        assert mode in ('development','validation')
        official(mode)
