"""DL-only candidate that checks price evidence after the frozen automatic entry."""
from concurrent.futures import ProcessPoolExecutor, as_completed
from hashlib import sha256
from pathlib import Path
import json
import sys

from 价区缺失核对 import BASE, runtime, read, market_band
from 冻结评测 import points, metrics
from 成交地板换层 import evidence

HERE=Path(__file__).resolve().parent
LOCK=HERE/'候选冻结.json'
FILES=(Path(__file__),HERE/'成交地板换层.py',HERE/'价区缺失核对.py',BASE/'候选验收冻结.json')


def stamp():
    return {str(path):sha256(path.read_bytes()).hexdigest() for path in FILES}


def proof(worker,market,p):
    if p['grades']['dl']!='S' or p['bar']<97:
        return None
    from 未完成外沿试探的研究入口 import fixed
    from scripts.v3_benchmark.modular_v5 import dl_same_band_bridge as bridge
    from scripts.v3_benchmark.modular_v5.contracts import ModuleResult
    at,side,item=points(p)
    engine=worker.ty.engine
    ctx,spans,counts,raw=engine.observations(market,at,side)
    if raw.facts.get('selected_band') or raw.status=='measured':
        return None
    assert worker.deps.digest(ctx.dataset)==item
    end=at-int(fixed.measure_entry(ctx.dataset['bars'],side)['proposal_bars'])
    price=market_band(ctx,spans['selected_structure'],end)
    if price is None:
        return None
    price_object=ModuleResult('dl',ctx.key,'market_dl_pivot_proposal_v1','measured',price,
                              {'parent':spans['selected_structure']}).validate(ctx)
    record=bridge.measure(ctx,price_object)
    if record.status!='measured':
        return None
    original=fixed.trip_module.assess(ctx,raw)
    trial=fixed.trip_module.assess(ctx,record)
    if original['veto'] or not trial['veto']:
        return None
    moved=evidence(ctx.dataset['bars'],trial['observation'])
    if not moved or not moved['separated']:
        return None
    after=fixed.market_veto(ctx,spans,counts,price['selected_band'],engine.volume,'成交量')
    if fixed.early_witness(ctx,trial,after):
        return None
    return {'price':price,'physical_shift':moved,'break':trial['observation']}


def candidate(worker,market,base,details):
    if details is None:
        return base
    p=base['prediction']
    at,side,entry=points(p)
    menu=worker.ty.engine.menu(market)
    repaired=worker.deps.at(worker.ty.bank,market,menu,(at,side),'C')
    assert points(repaired)==(at,side,entry)
    assert repaired['grades']['dl']=='C'
    assert all(v=='不适用' for k,v in repaired['grades'].items() if k!='dl')
    anchor={k:p[k] for k in ('bar','direction','entry_sha')}
    return {**base,'prediction':repaired,'sf_observation':{**anchor,'sf':'不适用'},
            'ty_observation':{**anchor,'ty':'不适用','span':None,'launch':None},
            'dn_reason':None,'ty_reason':None,'basis':{
                'changed_dimensions':['dl'],'dl_reason':'换段后实际成交外沿已移动，前段根数不计入本次整理。'}}


def measure(rows):
    worker=runtime()
    out=[]
    with worker.deps.threadpool_limits(limits=1):
        for row,outcome in rows:
            market=row['dataset']
            p=outcome['prediction']
            # Installed price evidence already exists at these entries.
            # All other auto S entries can be screened without supplying a GT point.
            if p['grades']['dl']!='S':
                continue
            evidence=proof(worker,market,p)
            if evidence is not None:
                repaired=candidate(worker,market,outcome,evidence)
                out.append((row['id'],{'evidence':evidence,'outcome':repaired}))
    return out


def main(role,workers):
    seal=stamp()
    if role=='validation':
        assert read(LOCK)['hashes']==seal
    rows=read(BASE/(role+'-冻结输入.json'))
    old_trial=read(BASE/(role+'-单因素门禁.json'))['recomputed']
    baseline={r['id']:old_trial.get(r['id'],r['live']) for r in rows}
    jobs=[(r,baseline[r['id']]) for r in rows if baseline[r['id']]['prediction']['grades']['dl']=='S']
    altered={}
    with ProcessPoolExecutor(workers) as pool:
        futures=[pool.submit(measure,jobs[i::workers]) for i in range(workers) if jobs[i::workers]]
        for work in as_completed(futures):
            altered.update(work.result())
    outputs={**baseline,**{key:r['outcome'] for key,r in altered.items()}}
    pre,b=metrics(rows,baseline)
    post,a=metrics(rows,outputs)
    changes=[]
    for r in rows:
        key=r['id']
        if key in altered:
            changes.append({'id':key,'symbol':r['dataset']['symbol'],'sample':r['sample'],
                            'before':b[key],'after':a[key],
                            'group':[r['reference'].get('group'),baseline[key]['prediction']['group'],
                                     outputs[key]['prediction']['group']]})
    lost=[r['symbol'] for r in changes if any(value and not r['after'][d] for d,value in r['before'].items())]
    gained=[r['symbol'] for r in changes if not r['before']['dl'] and r['after']['dl']]
    report={'before':pre,'after':post,'gained':gained,'lost':lost,'changes':changes,'actual':altered,'hashes':seal}
    with (HERE/(role+'-换层门禁验收.json')).open('x') as f:
        json.dump(report,f,ensure_ascii=False,allow_nan=False,indent=2)
    print(role,'strict',pre['dl_hit'],post['dl_hit'],'gain',gained,'loss',lost,
          'opportunities',(pre['opportunity_hit'],post['opportunity_hit']),flush=True)
    if role=='development' and gained and not lost and post['opportunity_hit']>=pre['opportunity_hit']:
        with LOCK.open('x') as f:
            json.dump({'hashes':seal,'result':str(HERE/(role+'-换层门禁验收.json'))},f,ensure_ascii=False,indent=2)


if __name__=='__main__':
    main(sys.argv[1],int(sys.argv[2]))
