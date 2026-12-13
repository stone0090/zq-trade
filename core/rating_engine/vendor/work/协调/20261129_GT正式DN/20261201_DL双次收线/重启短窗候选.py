"""Apply the bounded new phase at independently detected second releases."""
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from pathlib import Path
import sys

from 穿远端收线候选 import BASE, HERE, SAVE, upstream, read
from 二次释放窗上界 import proposal
from v3_entry_events import measure_entry

PROOF=HERE/'二次释放窗上界预检.json'
AUX=HERE/'穿远端收线补证冷算.json'
LOCK=HERE/'重启短窗冻结.json'


def spec():
    assert read(upstream.LOCK)==upstream.definitions()
    files=(Path(__file__).resolve(),HERE/'二次释放窗上界.py',PROOF,AUX,
           HERE/'穿远端候选冻结.json',HERE/'重过原边候选冻结.json',
           HERE/'远端重启局部窗口.py',HERE/'原边重新收穿.py',upstream.LOCK)
    return {str(p):sha256(p.read_bytes()).hexdigest() for p in files}


def bound_for(chart,worker,old_point,target):
    _,_,counts,_=worker.ty.bank.engine.observations(chart,*target)
    at,side=target
    prefix=chart['bars'][:at+1]
    end=at-int(measure_entry(prefix,side)['proposal_bars'])
    bound=end-old_point[0]
    narrow=0<bound<90 and 0<counts.get('selected_structure',0)<90 and 0<counts.get('balance_envelope_32',0)<90
    return bound,bool(narrow)


def warm(chart,baseline):
    point=BASE.points(baseline['prediction'])[:2]
    if not proposal(chart,point):
        return None
    w=upstream.clock.runtime()
    with w.deps.threadpool_limits(limits=1):
        menu=w.ty.engine.menu(chart)
        eligible={tuple(v[:2]) for v in menu['coords']}
        chosen=proposal(chart,point,eligible)
        if not chosen:
            return None
        arm,proof=chosen
        target=(proof['at'],proof['side'])
        maximum,short=bound_for(chart,w,point,target)
        if arm=='original-rail' and not short:
            return None
        raw=w.deps.at(w.ty.bank,chart,menu,target)
        grade=raw['grades']['dl']
        selected=w.deps.at(w.ty.bank,chart,menu,target,'C') if short and grade=='S' else raw
        output=w.rate(chart,w.ty.sf.rate(chart,selected))
        final=BASE.points(output['prediction'])
        assert final==BASE.points(raw) and final[:2]==target
        assert final[2]==w.deps.digest(w.deps.Context.freeze(chart,*target).dataset)
    return dict(output=output,proof=proof|dict(arm=arm,bound=maximum,base_grade=grade,narrow=short))


def cold(chart):
    before=upstream.check(chart,False)
    delta=warm(chart,before['after'])
    return dict(delta=delta,sha=before['sha'])


def supplement_guard():
    arms=read(PROOF)['rows']
    check={r['symbol']:r for r in arms if r['scope']=='new-source'}
    data=read(AUX)
    moved=[r for r in data['rows'] if r['proof']]
    assert set(check)=={r['symbol'] for r in moved}
    for row in moved:
        peer=check[row['symbol']]
        assert peer['mode']=='outer' and peer['observation']==row['proof']
        assert tuple(peer['target'])==tuple(row['scores']['after'][:2])
        assert peer['target_prefix']==row['scores']['after'][2]
        assert peer['grade']==row['scores']['after'][3]
        assert peer['grade']!='S' or not peer['short_proposed']
    assert data['tally']['gain']>0 and data['tally']['loss']==0
    return data['tally']


def official(role):
    if role=='validation':
        dev=read(HERE/'development-重启短窗验收.json')
        assert dev['accepted'] and dev['score']['all']['gains']
        supplement_guard()
    records,prior=BASE.accepted(role)
    assert not read(upstream.HERE/(role+'-同段支撑已起验收.json'))['changes']
    with ProcessPoolExecutor(6) as pool:
        result=pool.map(warm,(r['dataset'] for r in records),(prior[r['id']] for r in records),chunksize=4)
        changed={r['id']:v for r,v in zip(records,result,strict=True) if v}
    new=prior|{k:v['output'] for k,v in changed.items()}
    compare=BASE.scope_score(records,prior,new)
    accepted=not any(x['losses'] for x in compare.values())
    checks=[r for r in records if r['id'] in changed]
    if checks:
        with ProcessPoolExecutor(min(6,len(checks))) as pool:
            frozen=pool.map(cold,(r['dataset'] for r in checks))
            for r,actual in zip(checks,frozen,strict=True):
                v=changed[r['id']]
                assert actual['sha']==r['input_sha'] and actual['delta']['proof']==v['proof']
                assert all(actual['delta']['output'][f]==v['output'][f] for f in BASE.PUBLIC)
    review=[]
    if role=='validation':
        for x in compare.values():
            x['gain_count']=len(x.pop('gains'))
            x['loss_count']=len(x.pop('losses'))
    else:
        review=[dict(symbol=r['dataset']['symbol'],proof=changed[r['id']]['proof'],
                     before=prior[r['id']]['prediction'],after=new[r['id']]['prediction']) for r in checks]
    SAVE(HERE/(role+'-重启短窗验收.json'),dict(accepted=accepted,changes=len(changed),
                                             cold_checks=len(checks),score=compare,review=review))
    x=compare['all']
    print(role,accepted,len(changed),x['before']['dl_hit'],x['after']['dl_hit'],flush=True)


if __name__=='__main__':
    mode=sys.argv[1]
    if mode=='lock':
        evidence=read(PROOF)['rows']
        assert any(r['scope']=='development' and r['grade']=='S' and r['short_proposed'] and
                   any(tuple(x[:2])==tuple(r['target']) and x[-1]=='C' for x in r['ref']) for r in evidence)
        print('supplement guard',supplement_guard(),flush=True)
        SAVE(LOCK,spec())
    else:
        assert read(LOCK)==spec()
        assert mode in ('development','validation')
        official(mode)
