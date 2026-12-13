"""Re-evaluate the DL pass through the existing market rating chain."""
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import sys

from 重复低沿与有效上沿 import HERE,PRIOR,witness
from 本轮基线 import BASE,FOLLOW,extra,metrics,points,read
from 跳空前未重建收线 import current
from 同段首破收线 import LOCK as PRIOR_LOCK

LOCK=HERE/'双边接续放行冻结.json'
DISCOVERY=HERE/'低沿证据开发及补证.json'


def seal():
    files=(Path(__file__).resolve(),HERE/'重复低沿与有效上沿.py',DISCOVERY,PRIOR_LOCK,
           PRIOR/'提前收线的低沿证据.py',PRIOR/'研究行情入口.py')
    return {str(p):sha256(p.read_bytes()).hexdigest() for p in files}


def prepare():
    evidence=read(DISCOVERY)
    assert evidence['scores'].get('auxiliary/gain',0)>0
    assert not any(k.endswith('/loss') and v for k,v in evidence['scores'].items())
    with LOCK.open('x') as f:
        json.dump(seal(),f,ensure_ascii=False,indent=2)


def apply(worker,market,old,q):
    point=points(old['prediction'])
    base=worker.deps.at(worker.ty.bank,market,worker.ty.engine.menu(market),point[:2],'S')
    assert points(base)==point and base['grades']['dl']=='S'
    sf=worker.ty.sf.rate(market,base)
    newer=worker.rate(market,sf)
    assert points(newer['prediction'])==point
    assert newer['prediction']['grades']['dl']=='S'
    return dict(output=newer,evidence=q)


def actual(row,old,q):
    sys.path.insert(0,str(FOLLOW))
    from 同段换层候选 import runtime
    w=runtime()
    with w.deps.threadpool_limits(limits=1):
        return apply(w,row['dataset'],old,q)


def rate(role):
    assert read(LOCK)==seal()
    rows,b=current(role)
    work=[]
    for r in rows:
        k=r['id']
        p=b[k]['prediction']
        if p['grades']['dl']!='C':
            continue
        o=read(BASE/(role+'-实际结构')/f'{k}.json')
        assert points(p)==points(o['live'])
        proof=witness(r['dataset']['bars'],o['auto']['end'],p['direction'])
        if proof:
            work.append((r,b[k],proof))
    moves={}
    if work:
        with ProcessPoolExecutor(min(5,len(work))) as pool:
            jobs=[pool.submit(actual,*item) for item in work]
            for (r,_,_),job in zip(work,jobs,strict=True):
                moves[r['id']]=job.result()
    out=b|{k:v['output'] for k,v in moves.items()}
    pre,left=metrics(rows,b)
    post,right=metrics(rows,out)
    changed=[dict(id=r['id'],symbol=r['dataset']['symbol'],before=left[r['id']],after=right[r['id']],
                  groups=[r['reference'].get('group'),b[r['id']]['prediction']['group'],
                          out[r['id']]['prediction']['group']])
             for r in rows if r['id'] in moves]
    gains=[r['symbol'] for r in changed if not r['before']['dl'] and r['after']['dl']]
    losses=[r['symbol'] for r in changed if any(v and not r['after'][d] for d,v in r['before'].items())]
    with (HERE/(role+'-双边接续放行验收.json')).open('x') as f:
        json.dump(dict(before=pre,after=post,changes=changed,gains=gains,losses=losses,actual=moves),
                  f,ensure_ascii=False,allow_nan=False,indent=2)
    print(role,pre['dl_hit'],post['dl_hit'],gains,losses,flush=True)


def cold(row):
    from 研究行情入口 import replay,runtime
    from v3_entry_events import measure_entry
    m=row['dataset']
    w=runtime()
    with w.deps.threadpool_limits(limits=1):
        cold=replay(w,m)
        pred=cold['updated']['prediction']
        pt=points(pred)
        if pt!=row['p'] or pred['grades']['dl']!='C':
            raise RuntimeError('Supplement entry no longer comparable')
        t,side,_=pt
        end=t-int(measure_entry(m['bars'][:t+1],side)['proposal_bars'])
        assert end==row['end']
        q=witness(m['bars'],end,side)
        if q is None:
            raise RuntimeError('Supplement market facts no longer agree')
        result=apply(w,m,cold['updated'],q)
    assert result['output']['prediction']['grades']['dl']==row['recorded']
    print(row['symbol'],pred['grades']['dl'],result['output']['prediction']['grades']['dl'],flush=True)
    return dict(symbol=row['symbol'],prior=pred,**result)


def supplement():
    assert read(LOCK)==seal()
    ids={r['symbol'] for r in read(DISCOVERY)['changes'] if r['role']=='auxiliary'}
    rows=[r for r in extra() if r['symbol'] in ids]
    with ProcessPoolExecutor(min(5,len(rows))) as pool:
        evidence=list(pool.map(cold,rows))
    with (HERE/'双边接续补证冷算.json').open('x') as f:
        json.dump(evidence,f,ensure_ascii=False,allow_nan=False,indent=2)


if __name__=='__main__':
    task=sys.argv[1]
    if task=='prepare':
        prepare()
    elif task=='supplement':
        supplement()
    else:
        rate(task)
