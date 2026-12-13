"""Run the frozen disjoint-shelf proof through the established DL/SF propagation."""
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import sys

from 同向推进的第九十根 import HERE,PREV,read
from 单根收盘换层 import witness
from 本轮基线 import metrics,points
from 跳空前未重建收线 import current
from 同段首破收线 import LOCK as PREVIOUS_LOCK
from 新成交层门禁 import apply

LOCK=HERE/'收盘换层候选冻结.json'
PRECHECK=HERE/'单根收盘换层预检.json'
PUBLIC=('prediction','sf_observation','ty_observation','basis','ty_reason','dn_reason')


def seal():
    paths=(Path(__file__).resolve(), HERE/'单根收盘换层.py', PRECHECK,
           HERE/'补抽预登记.json',HERE/'补抽人工冻结.json',PREVIOUS_LOCK,
           PREV.parent/'20261201_DL双边复核'/'新成交层门禁.py',
           PREV.parent/'20261201_DL价区接续'/'研究行情入口.py')
    return {str(p):sha256(p.read_bytes()).hexdigest() for p in paths}


def prepare():
    data=read(PRECHECK)
    assert not any('/body_or_gap/loss' in n and v for n,v in data['counts'].items())
    assert data['counts']['new-manual/body_or_gap/gain']>=2
    with LOCK.open('x') as f:
        json.dump(seal(),f,ensure_ascii=False,indent=2)


def observe(market,old):
    from v3_entry_events import measure_entry
    p=old['prediction']
    if p['grades']['dl']!='S':
        return None
    at,side,_=points(p)
    bars=market['bars'][:at+1]
    end=at-int(measure_entry(bars,side)['proposal_bars'])
    return witness(bars,end).get('body_or_gap')


def fixed(market,old,proof):
    from 研究行情入口 import runtime
    w=runtime()
    with w.deps.threadpool_limits(limits=1):
        return apply(w,market,old,proof)


def scope_score(rows,old,new):
    table={}
    for scope in ('all','old'):
        take=[r for r in rows if scope=='all' or r['sample']==scope]
        if not take:
            continue
        before,x=metrics(take,old)
        after,y=metrics(take,new)
        live,z=metrics(take,{r['id']:r['live'] for r in take})
        losses=[]
        gains=[]
        for r in take:
            k=r['id']
            group=r['reference'].get('group')
            p=old[k]['prediction']['group']
            q=new[k]['prediction']['group']
            old_group=r['live']['prediction']['group']
            if not x[k]['dl'] and y[k]['dl']:
                gains.append(r['dataset']['symbol'])
            lost=[d for d in x[k] if not y[k][d] and (x[k][d] or z[k][d])]
            if group and group in (p,old_group) and q!=group:
                lost.append('opportunity')
            if lost:
                losses.append(dict(symbol=r['dataset']['symbol'],lost=lost))
        table[scope]=dict(before=before,after=after,live=live,gains=gains,losses=losses)
    return table


def official(role):
    rows,old=current(role)
    active=[]
    for row in rows:
        k=row['id']
        proof=observe(row['dataset'],old[k])
        if proof:
            active.append((row,old[k],proof))
    changed={}
    if active:
        with ProcessPoolExecutor(min(5,len(active))) as pool:
            jobs=[pool.submit(fixed,row['dataset'],entry,q) for row,entry,q in active]
            changed={r['id']:job.result() for (r,_,_),job in zip(active,jobs,strict=True)}
    new=old|{k:v['output'] for k,v in changed.items()}
    score=scope_score(rows,old,new)
    review=[dict(symbol=r['dataset']['symbol'],id=r['id'],
                 before=old[r['id']]['prediction'],after=new[r['id']]['prediction'])
            for r,_,_ in active]
    with (HERE/(role+'-收盘换层验收.json')).open('x') as f:
        json.dump(dict(score=score,review=review,actual=changed),f,ensure_ascii=False,allow_nan=False,indent=2)
    q=score['all']
    print(role,q['before']['dl_hit'],q['after']['dl_hit'],q['gains'],q['losses'],flush=True)


def replay(market,w):
    from 研究行情入口 import replay as base_replay
    previous=base_replay(w,market)
    old=previous['updated']
    proof=observe(market,old)
    applied=apply(w,market,old,proof) if proof else None
    return dict(input_sha=previous['input_sha'],before=old,
                output=applied['output'] if applied else old,proof=proof,
                independent=applied['independent'] if applied else None)


def request(market):
    from 研究行情入口 import runtime
    w=runtime()
    with w.deps.threadpool_limits(limits=1):
        r=replay(market,w)
    return r


def cold():
    work=[]
    for role in ('development','validation'):
        rows,old=current(role)
        report=read(HERE/(role+'-收盘换层验收.json'))['actual']
        work.extend((r,old[r['id']],report[r['id']]) for r in rows if r['id'] in report)
    if not work:
        return
    with ProcessPoolExecutor(min(5,len(work))) as pool:
        out=[pool.submit(request,r['dataset']) for r,_,_ in work]
        success=[]
        for (r,b,expected),job in zip(work,out,strict=True):
            o=json.loads(json.dumps(job.result(),ensure_ascii=False,allow_nan=False))
            assert o['input_sha']==r['input_sha']
            assert all(o['before'][k]==b[k] and o['output'][k]==expected['output'][k] for k in PUBLIC)
            assert o['proof']==expected['proof'] and o['independent']==expected['independent']
            success.append(dict(id=r['id'],symbol=r['dataset']['symbol'],out=o))
    with (HERE/'收盘换层正式行情冷算.json').open('x') as f:
        json.dump(success,f,ensure_ascii=False,allow_nan=False,indent=2)
    print('cold',[(r['symbol'],r['out']['output']['prediction']['grades']['dl']) for r in success],flush=True)


if __name__=='__main__':
    mode=sys.argv[1]
    if mode=='prepare':
        prepare()
    else:
        assert read(LOCK)==seal()
        if mode=='cold':
            cold()
        else:
            if mode not in ('development','validation'):
                raise ValueError(mode)
            official(mode)
