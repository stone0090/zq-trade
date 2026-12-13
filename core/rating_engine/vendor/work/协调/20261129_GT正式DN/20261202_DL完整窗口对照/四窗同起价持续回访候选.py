"""Retain an actual 90-bar structure when all measured windows agree and price keeps returning."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from multiprocessing import get_context
from pathlib import Path
import sys

import numpy as np

from 本轮已验DL基线 import BASE, accepted, automatic, receipt
from 同向已释放短窗上界候选 import upstream
from 早期DL入力取证 import inputs
from 形态输入单因素 import CAPTURE
from 新来源实际森林入参 import market_sources
from 旧突破候选回归验收 import check_before, read, write
from 尾段形态初判候选 import result
from scripts.v3_benchmark.modular_v5.contracts import digest,Context
from scripts.v3_benchmark.modular_v5.facts import plain
from v3_entry_events import measure_entry

HERE=Path(__file__).resolve().parent
WIDTH=32
NEAR_BEGIN=16
SPANS=('selected_structure','balance_envelope_32','balance_envelope_64','balance_envelope_96')
LOCK=HERE/'四窗同起持续回访冻结.json'
PROOF=HERE/'四窗同起持续回访补证.json'
NATIVE=HERE/'新来源早期真实输入.json'
FIELDS=('v3_count','w32_count','w64_count','w96_count')


def sha(p):
    return sha256(p.read_bytes()).hexdigest()


def visits(chart, point):
    a,d=point[:2]
    bars=chart['bars'][:a+1]
    end=a-int(measure_entry(bars,d)['proposal_bars'])
    q=end-89
    if q<0:
        return None
    opening,high,low,closing=np.asarray([[b[k] for k in ('Open','High','Low','Close')]
                                       for b in bars[q:end+1]],dtype=float).T
    mid=(opening+closing)/2
    scale=float(np.median(high-low))
    center=mid[0]
    if scale<=0:
        return None
    touched=(abs(mid-center)<=scale)&(abs(closing-center)<=scale)
    trace=np.flatnonzero(np.diff(np.r_[False,touched,False]))
    runs=[(int(a+q),int(b-1+q)) for a,b in zip(trace[::2],trace[1::2],strict=True)]
    if len(runs)<3:
        return None
    dates=[b-a-1 for (_,a),(b,_) in zip(runs,runs[1:])]
    if max(*dates,end-runs[-1][1])>WIDTH:
        return None
    return dict(q=q,end=end,membership=[[a,b] for a,b in runs],largest_gap=max(dates),
                last_gap=end-runs[-1][1],center=float(center),typical=scale)


def overlap(spans,facts):
    end,q=facts['end'],facts['q']
    periods=[spans.get(k) for k in SPANS]
    if any(z is None for z in periods):
        return None
    starts=[a for a,_ in periods]
    if max(starts)>q or max(starts)-min(starts)>NEAR_BEGIN:
        return None
    if any(b<end for _,b in periods):
        return None
    return [list(p) for p in periods]


def reload(job):
    chart=job['chart']
    point=tuple(job['point'])
    fact=visits(chart,point)
    if fact is None:
        return None
    at,side,stamp=point
    assert stamp==digest(Context.freeze(chart,at,side).dataset)
    upstream.cold.__globals__['weights']()
    w=upstream.clock.runtime()
    with w.deps.threadpool_limits(limits=1):
        ctx,spans,counters,_=w.ty.bank.engine.observations(chart,at,side)
        assert digest(ctx.dataset)==stamp
        overlap_read=overlap(spans,fact)
        if not overlap_read:
            return None
        full,prior=automatic(chart)
        assert full==job['source']
        hit=result(prior)
        if hit==(*point,'C'):
            menu=w.ty.engine.menu(chart)
            fresh=w.deps.at(w.ty.bank,chart,menu,(at,side),'S')
            assert BASE.points(fresh)==point and fresh['grades']['dl']=='S'
            update=w.rate(chart,w.ty.sf.rate(chart,fresh))
            assert result(update)==(*point,'S')
        else:
            update=prior
    return plain(dict(before=prior,after=update,facts=dict(fact,spans=overlap_read,counts=counters)))


def replay(rows):
    if not rows:
        return []
    with ProcessPoolExecutor(min(6,len(rows)),mp_context=get_context('spawn')) as pool:
        return list(pool.map(reload,rows))


def supplement():
    measured={r['id']:r for r in read(CAPTURE)['rows']}
    source=[]
    for row in inputs():
        if row['role']=='development':
            continue
        values=measured[row['id']]['counts']
        counts=values.values()
        if min(counts)<90 or max(counts)-min(counts)>NEAR_BEGIN:
            continue
        chart=row['chart']
        fixed=row['point']
        source.append(dict(id=row['id'],symbol=row['symbol'],chart=chart,point=fixed,
                      source=digest(chart),expect=(*fixed,row['truth'])))
    measured={r['id']:r for r in read(NATIVE)['rows']}
    for row in market_sources():
        r=measured[row['id']]
        lengths=[r['features'][r['keys'].index(field)] for field in FIELDS]
        if min(lengths)<90 or max(lengths)-min(lengths)>NEAR_BEGIN:
            continue
        point=(*row['point'],row['id'])
        source.append(dict(id=row['id'],symbol=row['symbol'],chart=row['chart'],point=point,
                      source=row['id'],expect=(*point,row['truth'])))
    figures=Counter()
    ledger=[]
    for r,v in zip(source,replay(source),strict=True):
        expected=r['expect']
        facts=visits(r['chart'],r['point'])
        figures.update(n=1,active=v is not None)
        if not v:
            ledger.append(dict(symbol=r['symbol'],expected=expected,visits=facts,
                               geometric_overlap=False))
            continue
        a,b=(result(v[k]) for k in ('before','after'))
        figures.update(gain=a!=expected==b,loss=a==expected!=b,aligned=a[:3]==expected[:3])
        ledger.append(dict(symbol=r['symbol'],expected=expected,before=a,after=b,
                           geometric_overlap=True,evidence=v['facts']))
        print(r['symbol'],a[:2],a[-1],b[-1],expected[-1],flush=True)
    write(PROOF,dict(figures=figures,ledger=ledger))
    print(dict(figures),flush=True)


def material():
    paths=(Path(__file__),PROOF,CAPTURE,NATIVE,HERE/'本轮已验DL基线.py',receipt('development'),
           Path(check_before.__code__.co_filename),Path(Context.freeze.__code__.co_filename))
    return {str(p):sha(p) for p in paths}


def validate(role):
    assert read(LOCK)==material()
    stamp=sha(LOCK)
    if role=='validation':
        train=read(HERE/'development-四窗同起持续回访验收.json')
        assert train['lock']==stamp and train['accepted']
    rows,old=accepted(role)
    batch=[]
    for r in rows:
        k=r['id']
        p=result(old[k])
        chart=r['dataset']
        if p[-1]=='C' and visits(chart,p):
            batch.append(dict(id=k,chart=chart,source=r['input_sha'],point=p[:3]))
    updates={}
    for r,v in zip(batch,replay(batch),strict=True):
        if v:
            key=r['id']
            check_before(old[key],v['before'])
            assert result(v['after'])==(*r['point'],'S')
            updates[key]={k:v['after'][k] for k in BASE.PUBLIC if k in v['after']}
    score=BASE.scope_score(rows,old,old|updates)
    safe=all(not s['losses'] for s in score.values())
    for s in score.values():
        s['gain_count']=len(s['gains'])
        s['loss_count']=len(s['losses'])
        if role=='validation':
            del s['gains'],s['losses']
    write(HERE/f'{role}-四窗同起持续回访验收.json',dict(lock=stamp,training_anchor=sha(receipt(role)),
          accepted=safe,n=len(rows),geometric=len(batch),changed=len(updates),score=score))
    s=score['all']
    if role=='validation' and safe and s['gain_count']:
        write(HERE/'四窗同起持续回访已验更新.json',dict(lock=stamp,outputs=updates))
    print(role,len(rows),len(batch),len(updates),safe,s['before']['dl_hit'],s['after']['dl_hit'],
          s['gain_count'],s['loss_count'],flush=True)


if __name__=='__main__':
    task=sys.argv[1]
    if task=='supplement':
        supplement()
    elif task=='lock':
        info=read(PROOF)
        assert info['figures']['gain']>0 and not info['figures']['loss']
        write(LOCK,material())
    else:
        assert task in ('development','validation')
        validate(task)
