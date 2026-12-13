"""Resolve a real window conflict when two paid ranges are separated by opposed gaps."""
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from pathlib import Path
import sys

from 分歧窗口取证 import HERE, WINDOWS, upstream
from 分歧窗基准冷算 import BASE, cases, warm as earlier, read
from 短台两次换区 import witness
from 重启短窗候选 import LOCK as PRIOR, SAVE, spec as prior_spec
from 已验研究基线 import accepted
from v3_entry_events import measure_entry

ARM='confirmed_whole_gaps'
READY=HERE/'两次脱离单因素预检.json'
LOCK=HERE/'分歧窗换区冻结.json'


def spec():
    assert read(PRIOR)==prior_spec()
    paths=(Path(__file__).resolve(),HERE/'短台两次换区.py',READY,PRIOR,PRIOR.parent/'重启短窗已验评分.json',
           HERE/'同点训练及补证分歧.json',HERE/'分歧窗人工冻结.json',
           HERE/'分歧窗裸图输入.json',HERE/'分歧窗基准冷算.json')
    return {str(p):sha256(p.read_bytes()).hexdigest() for p in paths}


def warm(chart,old):
    p=old['prediction']
    at,side,stamp=BASE.points(p)
    if p['grades']['dl']!='S' or side not in ('long','short') or at is None or at<96:
        return None
    bars=chart['bars'][:at+1]
    end=at-int(measure_entry(bars,side)['proposal_bars'])
    q=end-89
    # Geometry first, then obtain the two actual competing windows.
    # Placeholder left bounds enter only the computational fast path.
    if not witness(bars,at,end,side,dict(zip(WINDOWS[:2],(q,q+1),strict=True))).get(ARM):
        return None
    w=upstream.clock.runtime()
    with w.deps.threadpool_limits(limits=1):
        ctx,spans,_,_=w.ty.bank.engine.observations(chart,at,side)
        assert w.deps.digest(ctx.dataset)==stamp
        actual={k:v[0] for k,v in spans.items() if v is not None}
        proof=witness(bars,at,end,side,actual).get(ARM)
        if not proof:
            return None
        menu=w.ty.engine.menu(chart)
        rating=w.deps.at(w.ty.bank,chart,menu,(at,side),'C')
        out=w.rate(chart,w.ty.sf.rate(chart,rating))
    x=out['prediction']
    assert BASE.points(x)==(at,side,stamp) and x['grades']['dl']=='C'
    return dict(proof=proof,output=out)


def cold(chart):
    old=upstream.check(chart,False)
    shifted=earlier(chart,old['after'])
    before=shifted['output'] if shifted else old['after']
    changed=warm(chart,before)
    return dict(sha=old['sha'],before=before,after=changed['output'] if changed else before,delta=changed)


def supplement():
    data=read(HERE/'分歧窗基准冷算.json')['rows']
    positive={r['symbol'] for r in read(READY)['cases'] if r['role']=='new-disagreement' and
              ARM in r['proof'] and r['prior']=='S' and r['truth']=='C'}
    raw={r['symbol']:r['full'] for r in cases() if r['symbol'] in positive}
    with ProcessPoolExecutor(min(6,len(raw))) as pool:
        updates=dict(zip(raw,pool.map(cold,raw.values()),strict=True))
    out=[]
    hits=[0,0]
    added=lost=n=0
    for row in data:
        wanted=row['reference']['grade']
        if wanted is None:
            continue
        old=tuple(row['auto'])
        after=old
        proof=None
        if row['symbol'] in updates:
            change=updates[row['symbol']]
            assert change['sha']==row['sha'] and change['delta']
            x=change['before']['prediction']
            assert (*BASE.points(x),x['grades']['dl'])==old
            x=change['after']['prediction']
            after=(*BASE.points(x),x['grades']['dl'])
            proof=change['delta']['proof']
        label=(*row['entry'],wanted)
        before_ok,after_ok=(r==label for r in (old,after))
        hits[0]+=before_ok
        hits[1]+=after_ok
        added+=after_ok and not before_ok
        lost+=before_ok and not after_ok
        n+=1
        out.append(dict(symbol=row['symbol'],reference=label,before=old,after=after,proof=proof))
    SAVE(HERE/'分歧窗换区补证冷算.json',
         dict(n=n,before=hits[0],after=hits[1],gains=added,losses=lost,rows=out))
    print('supplement',n,hits,added,lost,flush=True)


def validate(role):
    if role=='validation':
        dev=read(HERE/'development-分歧窗换区验收.json')
        aux=read(HERE/'分歧窗换区补证冷算.json')
        assert dev['accepted'] and aux['gains']>0 and not aux['losses']
    records,old=accepted(role)
    changes={}
    with ProcessPoolExecutor(6) as pool:
        for r,x in zip(records,pool.map(warm,(r['dataset'] for r in records),
                        (old[r['id']] for r in records),chunksize=5),strict=True):
            if x:
                changes[r['id']]=x
    reviewed=BASE.scope_score(records,old,old|{i:v['output'] for i,v in changes.items()})
    okay=not any(v['losses'] for v in reviewed.values())
    touched=[r for r in records if r['id'] in changes]
    if touched:
        with ProcessPoolExecutor(min(6,len(touched))) as pool:
            for r,x in zip(touched,pool.map(cold,(r['dataset'] for r in touched)),strict=True):
                o=changes[r['id']]
                assert x['sha']==r['input_sha'] and x['delta']['proof']==o['proof']
                assert all(x['after'][field]==o['output'][field] for field in BASE.PUBLIC)
    if role=='validation':
        for x in reviewed.values():
            x['gain_count']=len(x.pop('gains'))
            x['loss_count']=len(x.pop('losses'))
    SAVE(HERE/(role+'-分歧窗换区验收.json'),dict(accepted=okay,changes=len(changes),
                                            cold_checks=len(touched),score=reviewed))
    v=reviewed['all']
    print(role,okay,len(changes),v['before']['dl_hit'],v['after']['dl_hit'],flush=True)


if __name__=='__main__':
    op=sys.argv[1]
    if op=='lock':
        record=read(READY)['counts']
        assert record[f'new-disagreement/{ARM}/gain']
        assert not any(k.endswith(f'/{ARM}/loss') and v for k,v in record.items())
        SAVE(LOCK,spec())
    else:
        assert read(LOCK)==spec()
        if op=='supplement':
            supplement()
        else:
            assert op in ('development','validation')
            validate(op)
