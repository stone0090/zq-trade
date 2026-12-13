"""Apply trained cut-ownership evidence at the actual selected coordinate."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from multiprocessing import get_context
from pathlib import Path
import sys

import joblib

from 多切点整理归属 import probes
from 多切点全训练校准 import probability, propose, source_group, REPORT, WEIGHTS, NATIVE
from 往返特征分来源评分边界 import GROUP
from 成交往返与旧窗可信边界候选 import measure_at
from 本轮已验DL基线 import BASE, accepted, automatic, receipt, result
from 同向已释放短窗上界候选 import upstream, regrade
from 四窗同起价持续回访候选 import visits
from 九十根前已成交新段保护 import established
from 早期DL入力取证 import inputs
from 形态输入单因素 import CAPTURE
from 新来源实际森林入参 import market_sources
from 旧突破候选回归验收 import check_before, read, write
from scripts.v3_benchmark.modular_v5.contracts import digest
from scripts.v3_benchmark.modular_v5.facts import plain

HERE=Path(__file__).resolve().parent
LOCK=HERE/'多切点候选冻结.json'
PROOF=HERE/'多切点完整行情补证.json'
COORD=HERE/'多切点行情不变量.json'


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def quotation_signal(model, chart, point, grade, limits):
    measured=probes(chart,point)
    if measured is None:
        return None
    p,info=probability(model,measured)
    if not any(propose(grade,p,b)!=grade for b in limits.values()):
        return None
    if grade=='S' and established(chart,point) is not None:
        return None
    if grade=='C' and visits(chart,point) is None:
        return None
    return (p,info)


def rating(point, original, updated, signal, chart):
    a,d,h=point
    w=upstream.clock.runtime()
    if updated=='C':
        actual=regrade(w,chart,*point)
    else:
        menu=w.ty.engine.menu(chart)
        fresh=w.deps.at(w.ty.bank,chart,menu,(a,d),'S')
        assert BASE.points(fresh)==point and fresh['grades']['dl']=='S'
        actual=w.rate(chart,w.ty.sf.rate(chart,fresh))
    assert result(actual)==(*point,updated)
    return plain(dict(before=original,after=actual,proof=signal))


def run(job):
    point=tuple(job['point'])
    grade=job['grade']
    chart=job['chart']
    raw=measure_at(chart,point)
    assert raw['stage'] in ('C','S')
    if raw['stage']!=grade:
        return None
    count=[raw['features'][raw['keys'].index(name)] for name in GROUP]
    cell=source_group(count)
    p,shape=job['shape']
    bounds=job['limits'][cell]
    updated=propose(grade,p,bounds)
    if updated==grade:
        return None
    source,old=automatic(chart)
    assert source==job['source']
    if result(old)!=(*point,grade):
        return plain(dict(before=old,after=old,proof=dict(p=p,group=cell,shape=shape)))
    return rating(point,old,updated,dict(p=p,group=cell,shape=shape),chart)


def parallel(jobs):
    if not jobs:
        return []
    with ProcessPoolExecutor(min(6,len(jobs)),mp_context=get_context('spawn')) as pool:
        return list(pool.map(run,jobs))


def supplementary():
    old={r['id']:r for r in inputs() if r['role']!='development'}
    new={r['id']:dict(r,point=(*r['point'],r['id'])) for r in market_sources()}
    return old|new


def supplement():
    calibration=read(REPORT)
    model=joblib.load(WEIGHTS)
    limits=calibration['limits']
    source=supplementary()
    jobs=[]
    for v in calibration['changes']:
        row=source[v['id']]
        p=tuple(row['point'])
        declared=tuple(v['point'])
        assert declared==p[:len(declared)]
        shape=quotation_signal(model,row['chart'],p,v['previous'],limits)
        if shape is None:
            continue
        jobs.append(dict(chart=row['chart'],point=p,source=digest(row['chart']),grade=v['previous'],
                         expect=(*p,v['grade']),symbol=row['symbol'],shape=shape,limits=limits))
    counts=Counter(n=len(jobs))
    ledger=[]
    cached={tuple(r['reference']):r for r in
            read(HERE/'往返特征真实原行情补证.json')['rows']}
    live=[r for r in jobs if tuple(r['expect']) not in cached]
    recalculated={r['expect']:v for r,v in zip(live,parallel(live),strict=True)}
    for r in jobs:
        gold=r['expect']
        reuse=cached.get(gold)
        if reuse is not None:
            before,after=[tuple(reuse[mode]) for mode in ('before','after')]
            proof=dict(previous_regrade_outcome=True,nomination=r['shape'])
        else:
            found=recalculated[gold]
            if not found:
                continue
            before,after=[result(found[mode]) for mode in ('before','after')]
            proof=found['proof']
        counts.update(activated=1, reused=reuse is not None, gain=after==gold!=before,
                      loss=before==gold!=after, changed=before!=after)
        ledger.append(dict(symbol=r['symbol'],reference=gold,before=before,after=after,proof=proof))
        print(r['symbol'],gold[:2],gold[-1],before[:2],before[-1],after[-1],flush=True)
    write(PROOF,dict(counts=counts,ledger=ledger,model=sha(WEIGHTS),limits=sha(REPORT)))
    print(dict(counts),flush=True)


def lock_contents():
    manifest=(
        Path(__file__), REPORT, WEIGHTS, PROOF, COORD,
        Path(probes.__code__.co_filename),
        Path(probability.__code__.co_filename),
        Path(measure_at.__code__.co_filename),
        Path(regrade.__code__.co_filename),
        Path(visits.__code__.co_filename),
        Path(established.__code__.co_filename),
        CAPTURE, NATIVE, receipt('development'),
        HERE/'本轮已验DL基线.py', HERE/'往返特征真实原行情补证.json',
    )
    return {str(p):sha(p) for p in manifest}


def validate(role):
    assert read(LOCK)==lock_contents()
    lock=sha(LOCK)
    if role=='validation':
        dev=read(HERE/'development-多切点候选验收.json')
        assert dev['accepted'] and dev['lock']==lock
    model=joblib.load(WEIGHTS)
    limits=read(REPORT)['limits']
    rows,old=accepted(role)
    archive={r['id']:r for r in read(CAPTURE)['rows'] if r['role']=='development'} if role=='development' else {}
    jobs=[]
    cache=0
    for row in rows:
        key=row['id']
        chart=row['dataset']
        point=result(old[key])
        grade=point[-1]
        shape=quotation_signal(model,chart,point,grade,limits)
        if shape is None:
            continue
        rec=archive.get(key)
        if rec is not None and tuple(rec['point'])==point[:3]:
            cache+=1
            group=source_group([rec['counts'][n] for n in GROUP])
            if propose(grade,shape[0],limits[group])==grade:
                continue
        jobs.append(dict(chart=chart,point=point[:3],source=row['input_sha'],key=key,
                         grade=grade,shape=shape,limits=limits))
    updates={}
    actual=0
    for row,v in zip(jobs,parallel(jobs),strict=True):
        if v is None:
            continue
        key=row['key']
        check_before(old[key],v['before'])
        actual+=1
        changed={name:v['after'][name] for name in BASE.PUBLIC if name in v['after']}
        if result(changed)!=result(old[key]):
            updates[key]=changed
    scores=BASE.scope_score(rows,old,old|updates)
    protection=all(not d['losses'] for d in scores.values())
    for d in scores.values():
        d.update(gain_count=len(d['gains']),loss_count=len(d['losses']))
        if role=='validation':
            del d['gains'],d['losses']
    write(HERE/f'{role}-多切点候选验收.json',dict(lock=lock,accepted=protection,scanned=len(rows),
                 pending=len(jobs),cached=cache,nomination=actual,changes=len(updates),
                 baseline=sha(receipt(role)),score=scores))
    expect=scores['all']
    if role=='validation' and protection and expect['gain_count']>0:
        write(HERE/'多切点候选已验更新.json',dict(lock=lock,outputs=updates))
    print(role,protection,len(jobs),actual,len(updates),expect['before']['dl_hit'],
          expect['after']['dl_hit'],expect['gain_count'],expect['loss_count'],flush=True)


if __name__=='__main__':
    mode=sys.argv[1]
    if mode=='supplement':
        supplement()
    elif mode=='lock':
        prove=read(PROOF)
        invariant=read(COORD)
        assert prove['model']==sha(WEIGHTS) and prove['limits']==sha(REPORT)
        assert prove['counts']['gain']>0 and not prove['counts']['loss']
        assert not invariant['differences']
        assert invariant['implementation']==sha(Path(probes.__code__.co_filename))
        assert invariant['model']==sha(WEIGHTS)
        write(LOCK,lock_contents())
    else:
        assert mode in ('development','validation')
        validate(mode)
