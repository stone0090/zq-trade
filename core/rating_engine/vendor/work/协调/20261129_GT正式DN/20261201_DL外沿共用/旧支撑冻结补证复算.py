"""Run the defended rail and prior-phase registration through the full scoring chain."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from pathlib import Path
import sys

from 完整成交越界解除旧支撑 import HERE,witness as old_witness,sources_with_fixed_reference
from 九十根前已经发生完整回摆 import witness
from 两次被拒的启动外沿 import read
from 回摆短端候选 import BASE,cold,LOCK as PRIOR,seal as prior_seal,clock,store

sys.path.insert(0,str(HERE.parent/'20261201_DL双边复核'))
from 双边接续放行 import apply
LOCK=HERE/'同段支撑已起冻结.json'
OLD_PRE=HERE/'完整成交越界保护预检.json'
NEW_PRE=HERE/'九十根前状态已转预检.json'


def definitions():
    drawn=read(HERE/'新支撑补证抽样冻结.json')
    assert read(PRIOR)==prior_seal()
    for name,val in drawn['proof_dependencies'].items():
        assert sha256((HERE/name).read_bytes()).hexdigest()==val
    paths=(Path(__file__).resolve(),PRIOR,LOCK.parent/'九十根前已经发生完整回摆.py',
           OLD_PRE,NEW_PRE,HERE/'新支撑补证人工冻结.json',HERE/'新支撑补证抽样冻结.json',
           HERE.parent/'20261201_DL双边复核'/'双边接续放行.py')
    return {str(x):sha256(x.read_bytes()).hexdigest() for x in paths}


def proof_for(chart,before,compare):
    from v3_entry_events import measure_entry
    p=before['prediction']
    if p['grades']['dl']!='C' or p['direction'] not in ('long','short'):
        return None,None
    at,side,_=BASE.points(p)
    b=chart['bars'][:at+1]
    e=at-int(measure_entry(b,side)['proposal_bars'])
    new=witness(b,e,side)
    old=old_witness(b,e,side) if compare else None
    if new is not None and compare:
        assert old is not None
    return old,new


def warm(chart,before):
    w=clock.runtime()
    with w.deps.threadpool_limits(limits=1):
        _,proof=proof_for(chart,before,False)
        return apply(w,chart,before,proof) if proof is not None else None


def check(ch,compare=True):
    # Load the sealed research weights through the upstream cold entry before
    # the formal runtime records its own file-access set.
    result=cold(ch)
    w=clock.runtime()
    before=result['after']
    with w.deps.threadpool_limits(limits=1):
        old,new=proof_for(ch,before,compare)
        changed=apply(w,ch,before,new) if new is not None else None
    output=changed['output'] if changed else before
    return dict(before=before,after=output,old_proof=old,new_proof=new,sha=result['sha'])


def supplements():
    drawn=read(HERE/'新支撑补证抽样冻结.json')
    info=read(HERE/'新支撑补证人工冻结.json')
    path=HERE/'新支撑补证裸图输入.json'
    assert info['inputs']==drawn['input_sha']==sha256(path.read_bytes()).hexdigest()
    assert info['notes']==sha256((HERE/'新支撑补证人工记录.md').read_bytes()).hexdigest()
    selected={r['id'] for r in read(OLD_PRE)['rows']}
    tests=[dict(symbol=r['symbol'],scope='new',chart=r['full'],
                ref=(r['at'],r['side'],r['prefix']['sha256']),truth=info['refs'][r['prefix']['sha256']])
           for r in read(path)]
    tests.extend(dict(symbol=r['chart']['symbol'],scope='design',chart=r['chart'],
                      ref=r['entry'],truth=r['truth'])
                 for r in sources_with_fixed_reference() if r['id'] in selected)
    count=Counter()
    out=[]
    with ProcessPoolExecutor(min(len(tests),6)) as pool:
        for r,x in zip(tests,pool.map(check,(r['chart'] for r in tests)),strict=True):
            flag=r['scope']
            arms=('before','after')
            outputs=[x[k]['prediction'] for k in arms]
            at=BASE.points(outputs[0])
            assert all(BASE.points(v)==at for v in outputs)
            aligned=at==tuple(r['ref'])
            grades={k:v['grades']['dl'] for k,v in zip(arms,outputs,strict=True)}
            if aligned and r['truth'] is not None:
                count[f'{flag}/n']+=1
                for k,g in grades.items():
                    count[f'{flag}/{k}']+=g==r['truth']
            out.append({k:v for k,v in r.items() if k!='chart'}|
                       dict(aligned=aligned,grades=grades,first_point=at,
                            previous_rule_trigger=x['old_proof'] is not None,receipt=x))
    store(HERE/'旧支撑新图正式行情冷算.json',dict(counts=dict(count),rows=out))
    print(dict(count),flush=True)
    for r in out:
        print(r['scope'],r['symbol'],r['truth'],r['aligned'],r['grades'],flush=True)


def recount():
    # The retained original cold run is complete. Normalize reference
    # coordinates consistently with points() when auditing its results.
    raw=read(HERE/'旧支撑新图正式行情冷算-坐标类型修正前.json')
    counts=Counter()
    for row in raw['rows']:
        out=row['receipt']
        prior,latest=(out[k]['prediction'] for k in ('before','after'))
        before=BASE.points(prior)
        assert before==BASE.points(latest)==tuple(row['first_point'])
        row['aligned']=before==tuple(row['ref'])
        if not row['aligned'] or row['truth'] is None:
            continue
        tag=row['scope']
        counts[f'{tag}/n']+=1
        counts[f'{tag}/before']+=prior['grades']['dl']==row['truth']
        counts[f'{tag}/after']+=latest['grades']['dl']==row['truth']
    store(HERE/'旧支撑新图正式行情冷算.json',dict(counts=dict(counts),rows=raw['rows']))
    print(dict(counts),flush=True)


def official(role):
    if role=='validation':
        assert read(HERE/'development-同段支撑已起验收.json')['accepted']
        h=read(HERE/'旧支撑新图正式行情冷算.json')['counts']
        assert h['design/after']>h['design/before'] and h.get('new/after',0)>=h.get('new/before',0)
    rows,state=BASE.accepted(role)
    precedent=PRIOR.parent/(role+'-回摆短端验收.json')
    assert not read(precedent)['changes']
    with ProcessPoolExecutor(6) as pool:
        files=pool.map(warm,(r['dataset'] for r in rows),(state[r['id']] for r in rows),chunksize=4)
        changes={r['id']:v for r,v in zip(rows,files,strict=True) if v}
    scored=BASE.scope_score(rows,state,state|{k:v['output'] for k,v in changes.items()})
    accepted=not any(v['losses'] for v in scored.values())
    altered=[r for r in rows if r['id'] in changes]
    if altered:
        with ProcessPoolExecutor(min(6,len(altered))) as p:
            actual=p.map(check,(r['dataset'] for r in altered),(False for _ in altered))
            for r,out in zip(altered,actual,strict=True):
                expected=changes[r['id']]
                assert out['sha']==r['input_sha'] and out['new_proof']==expected['evidence']
                assert all(out['after'][k]==expected['output'][k] for k in BASE.PUBLIC)
    if role=='validation':
        for x in scored.values():
            x['gain_count']=len(x.pop('gains'))
            x['loss_count']=len(x.pop('losses'))
    store(HERE/(role+'-同段支撑已起验收.json'),dict(accepted=accepted,changes=len(changes),
               score=scored,cold_checks=len(altered)))
    phase=scored['all']
    print(role, len(changes),phase['before']['dl_hit'],phase['after']['dl_hit'],accepted,flush=True)


if __name__=='__main__':
    op=sys.argv[1]
    if op=='lock':
        c=read(NEW_PRE)['counts']
        assert c['supplementary/verified/gain'] and not any(k.endswith('/verified/loss') for k in c)
        store(LOCK,definitions())
    else:
        assert read(LOCK)==definitions()
        if op=='supplement':
            supplements()
        elif op=='recount':
            recount()
        else:
            assert op in ('development','validation')
            official(op)
