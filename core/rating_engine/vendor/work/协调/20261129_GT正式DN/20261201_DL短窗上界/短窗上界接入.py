"""Pass a verified short-window override through the complete frozen DL and SF chain."""
from concurrent.futures import ProcessPoolExecutor,as_completed
from hashlib import sha256
import json
from pathlib import Path
import sys

from 原成交与后段归属 import HERE,witness
from 连续成交层的上界 import from_supplementary
from 本轮验收基线 import LOCK as BASE,accepted,replay as previous,seal as previous_seal
from 收盘换层门禁 import PUBLIC,apply,points,read,scope_score
from 研究行情入口 import runtime
from v3_entry_events import measure_entry

LOCK=HERE/'短窗上界候选冻结.json'
PRE=HERE/'新成交归属联合预检.json'


def files():
    assert read(BASE)==previous_seal()
    names=(Path(__file__).resolve(),BASE,PRE,HERE/'持续成交层预检.json',
           HERE/'固定九十根左侧对照.json',HERE/'连续成交层的上界.py',
           HERE/'保留九十根只换左侧行情.py',HERE/'原成交与后段归属.py')
    return {str(p):sha256(p.read_bytes()).hexdigest() for p in names}


def save(name,data):
    with (HERE/name).open('x') as f:
        json.dump(data,f,ensure_ascii=False,allow_nan=False,indent=2)


def seal():
    counts=read(PRE)['counts']
    assert counts['supplementary/joint/gain']>=2 and not counts.get('supplementary/joint/loss')
    assert not counts.get('development/joint/loss') and not counts.get('development/joint/unscored')
    save(LOCK.name,files())


def active(w,market,base):
    pred=base['prediction']
    if pred['grades']['dl']!='S':
        return None
    t,side,stamp=points(pred)
    bars=market['bars'][:t+1]
    end=t-int(measure_entry(bars,side)['proposal_bars'])
    facts=witness(market,pred,end)
    if not facts:
        return None
    new=apply(w,market,base,facts)
    assert points(new['output']['prediction'])==(t,side,stamp)
    assert new['output']['prediction']['grades']['dl']=='C'
    return new


def warm(market,base):
    w=runtime()
    with w.deps.threadpool_limits(limits=1):
        return active(w,market,base)


def cold(market):
    w=runtime()
    with w.deps.threadpool_limits(limits=1):
        prior=previous(market,w)
        old=prior['output']
        result=active(w,market,old)
    return dict(sha=prior['input_sha'],before=old,output=result['output'] if result else old,change=result)


def official(role):
    rows,old=accepted(role)
    with ProcessPoolExecutor(6) as pool:
        result=pool.map(warm,(r['dataset'] for r in rows),(old[r['id']] for r in rows),chunksize=3)
        moves={r['id']:v for r,v in zip(rows,result,strict=True) if v}
    note=scope_score(rows,old,old|{k:v['output'] for k,v in moves.items()})
    save(role+'-短窗上界验收.json',dict(score=note,moves=moves))
    s=note['all']
    print(role,s['before']['dl_hit'],s['after']['dl_hit'],len(s['gains']),len(s['losses']),flush=True)


def supplementary():
    set_={r['id']:r for r in from_supplementary()}
    use=[set_[r['id']] for r in read(PRE)['cases'] if r['role']=='supplementary' and r['accepted']]
    with ProcessPoolExecutor(min(len(use),6)) as pool:
        records=list(pool.map(cold,(r['chart'] for r in use)))
    for r,k in zip(use,records,strict=True):
        before=k['before']['prediction']
        assert k['sha']==r['id']
        assert points(before)==points(k['output']['prediction'])==tuple(r['entry'])
        assert before['grades']['dl']=='S' and k['output']['prediction']['grades']['dl']==r['truth']=='C'
    save('短窗上界补证冷算.json',records)
    print('补证实际重算',len(records),flush=True)


def confirm():
    work=[]
    for group in ('development','validation'):
        data,_=accepted(group)
        changes=read(HERE/(group+'-短窗上界验收.json'))['moves']
        work.extend((r,changes[r['id']]) for r in data if r['id'] in changes)
    if work:
        with ProcessPoolExecutor(min(len(work),6)) as pool:
            outputs=list(pool.map(cold,(r['dataset'] for r,_ in work)))
        for (r,warm),full in zip(work,outputs,strict=True):
            assert full['sha']==r['input_sha']
            assert all(warm['output'][k]==full['output'][k] for k in PUBLIC)
            assert warm['proof']==full['change']['proof']
        save('短窗上界固定变化冷算.json',outputs)
    print('固定行情冷算变动',len(work),flush=True)


if __name__=='__main__':
    mode=sys.argv[1]
    if mode=='lock':
        seal()
    else:
        assert read(LOCK)==files()
        if mode=='supplement':
            supplementary()
        elif mode=='confirm':
            confirm()
        else:
            assert mode in ('development','validation')
            official(mode)
