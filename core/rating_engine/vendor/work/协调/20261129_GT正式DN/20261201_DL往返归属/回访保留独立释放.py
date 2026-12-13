"""Requalify an earlier independent SF after a later primary DL veto."""
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import sys

from 久离后回访实际门禁 import HERE,LOCK as PRIOR_SEAL,seal as prior_seal
from 足长共识验收 import BASE,FOLLOW,baseline,metrics,points,read

LOCK=HERE/'独立释放保留冻结.json'


def preserve(worker,market,previous,updated):
    primary=updated['prediction']
    independent=previous['sf_observation']
    if independent['bar']>=primary['bar'] or independent['sf']!='3rd':
        return updated,None
    point,side,prefix=points(independent)
    ds=worker.deps.Context.freeze(market,point,side).dataset
    assert worker.deps.digest(ds)==prefix
    evidence=worker.ty.sf.first_gate(ds,point,side)
    if evidence is None or points(evidence)!=(point,side,prefix) or evidence['grades']['sf']!='3rd':
        return updated,None
    assert worker.ty.sf.qualified(evidence)
    # This was recomputed at its own previously selected earlier point.
    # The new later primary prediction and its own grade stay coupled.
    return {**updated,'sf_observation':independent},evidence


def fix(row,old,new):
    sys.path.insert(0,str(FOLLOW))
    from 同段换层候选 import runtime
    w=runtime()
    with w.deps.threadpool_limits(limits=1):
        outcome,prior=preserve(w,row['dataset'],old,new)
    return dict(output=outcome,evidence=prior)


def using(role):
    assert read(PRIOR_SEAL)==prior_seal()
    rows,old=baseline(role)
    before=read(HERE/(role+'-旧外沿保护门禁.json'))
    modified={k:a['output'] for k,a in before['actual'].items() if 'output' in a}
    rows_of={r['id']:r for r in rows}
    repair={}
    with ProcessPoolExecutor(max_workers=max(1,min(5,len(modified)))) as pool:
        pending={k:pool.submit(fix,rows_of[k],old[k],p) for k,p in modified.items()}
        for k,f in pending.items():
            repair[k]=f.result()
    updated=old|{k:r['output'] for k,r in repair.items()}
    a,prior=metrics(rows,old)
    b,after=metrics(rows,updated)
    d=[]
    for k in modified:
        row=rows_of[k]
        d.append(dict(id=k,symbol=row['dataset']['symbol'],before=prior[k],after=after[k],
                      groups=[row['reference'].get('group'),old[k]['prediction']['group'],
                              updated[k]['prediction']['group']]))
    return dict(before=a,after=b,only_dl_veto=before['after'],changed=d,actual=repair)


def files():
    watched=(Path(__file__).resolve(),PRIOR_SEAL,HERE/'development-旧外沿保护门禁.json',
             HERE/'development-独立释放保留验收.json',BASE/'候选验收冻结.json',FOLLOW/'候选冻结.json')
    return {str(p):sha256(p.read_bytes()).hexdigest() for p in watched}


def main(role):
    assert role in ('development','validation')
    if role=='validation':
        assert read(LOCK)==files()
    result=using(role)
    before,after=result['before'],result['after']
    lost=[a['symbol'] for a in result['changed'] if any(v and not a['after'][k] for k,v in a['before'].items())]
    gained=[a['symbol'] for a in result['changed'] if not a['before']['dl'] and a['after']['dl']]
    with (HERE/(role+'-独立释放保留验收.json')).open('x') as f:
        json.dump(result|dict(lost=lost,gained=gained),f,ensure_ascii=False,allow_nan=False,indent=2)
    print(role,'DL',before['dl_hit'],after['dl_hit'],'flat',before['flat'],after['flat'],
          'gain',gained,'loss',lost,flush=True)
    if role=='development' and not lost and after['whole']>=before['whole'] and after['opportunity_hit']>=before['opportunity_hit']:
        with LOCK.open('x') as f:
            json.dump(files(),f,ensure_ascii=False,indent=2)


if __name__=='__main__':
    main(sys.argv[1])
