"""Keep a previously qualified range when its actionable edge already had two tests."""
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import sys

from 久离后回访 import BASE,HERE,PREV,baseline,facts,points,source
from 足长共识验收 import FOLLOW,metrics,read

PRETEST=HERE/'旧外沿保护预检.json'
LOCK=HERE/'旧外沿保护冻结.json'
DISCOVERY=HERE/'久离后回访开发对照.json'


def proof(bars, at, side, witness):
    from outer_close_clock import crosses
    old=crosses(bars[:at+1],at,side,{at})
    first_departure=witness['departure'][0]
    protected=[r for r in old if r['last_test']<first_departure and
               witness['back'][1]-r['first_test']+1>=90]
    return dict(reset=witness,protected=protected)


def selected():
    development,old=baseline('development')
    rows={r['id']:dict(dataset=r['dataset'],p=points(old[r['id']]['prediction'])) for r in development}
    for a in read(PREV/'跨市场补证裸图输入.json'):
        digest=a['prefix']['sha256']
        rows[digest]=dict(dataset=a['prefix']['dataset'],p=(a['at'],a['side'],digest))
    test=[]
    for row in read(DISCOVERY)['selected']:
        if row['before']=='S':
            base=rows[row['id']]
            test.append(row|base)
    return test


def compare(work, enact):
    sys.path.insert(0,str(FOLLOW))
    from 同段换层候选 import candidate, runtime
    from scripts.v3_benchmark.modular_v5.facts import plain
    worker=runtime()
    done={}
    with worker.deps.threadpool_limits(limits=1):
        for r in work:
            at,s,h=r['p']
            market=r['dataset']
            reset=r['witness']
            result=proof(market['bars'],at,s,reset)
            payload=dict(before=r['before'],witness=plain(result))
            if enact and not result['protected']:
                initial=r['output']
                altered=candidate(worker,market,initial,result)
                assert points(altered['prediction'])==(at,s,h)
                assert altered['prediction']['grades']['dl']=='C'
                payload['output']=altered
            done[r['id']]=payload
    return done


def develop():
    checks=selected()
    with ProcessPoolExecutor(1) as pool:
        got=pool.submit(compare,checks,False).result()
    details=[]
    for r in checks:
        k=r['id']
        a=got[k]
        grade='S' if a['witness']['protected'] else 'C'
        details.append({key:r[key] for key in ('id','symbol','scope','truth','aligned')}|
                       dict(gate=grade,proof=a['witness']))
    balanced=[r for r in details if r['aligned'] and r['scope']=='development']
    supported=[r for r in details if r['scope']=='auxiliary' and r['aligned']]
    print('预检',[(r['symbol'],r['truth'],r['gate']) for r in details],flush=True)
    with PRETEST.open('x') as f:
        json.dump(details,f,ensure_ascii=False,allow_nan=False,indent=2)
    if all(r['truth']==r['gate'] for r in balanced) and sum(r['truth']==r['gate']=='C' for r in supported)>=2:
        with LOCK.open('x') as out:
            json.dump(seal(),out,ensure_ascii=False,indent=2)


def seal():
    bundle=(Path(__file__).resolve(),HERE/'久离后回访.py',DISCOVERY,PRETEST,
            BASE/'候选验收冻结.json',FOLLOW/'候选冻结.json')
    return {str(p):sha256(p.read_bytes()).hexdigest() for p in bundle}


def verify(role):
    assert read(LOCK)==seal()
    chosen,prior=baseline(role)
    work=[]
    for r in chosen:
        old=prior[r['id']]
        p=old['prediction']
        if p['grades']['dl']!='S':
            continue
        measured=source.read(BASE/(role+'-实际结构')/f"{r['id']}.json")
        assert points(p)==points(measured['live'])
        witness=facts(r['dataset']['bars'],measured['auto']['end'])
        if witness:
            work.append(dict(id=r['id'],dataset=r['dataset'],output=old,p=points(p),
                             before=p['grades']['dl'],witness=witness))
    got={}
    if work:
        with ProcessPoolExecutor(min(6,len(work))) as pool:
            for record in pool.map(compare,([r] for r in work),(True for _ in work)):
                got.update(record)
    changed={k:r['output'] for k,r in got.items() if 'output' in r}
    before,x=metrics(chosen,prior)
    after,y=metrics(chosen,prior|changed)
    details=[dict(id=r['id'],symbol=r['dataset']['symbol'],from_hit=x[r['id']],to_hit=y[r['id']],
                  grouping=[r['reference'].get('group'),prior[r['id']]['prediction']['group'],
                            changed[r['id']]['prediction']['group']])
             for r in chosen if r['id'] in changed]
    gains=[r['symbol'] for r in details if not r['from_hit']['dl'] and r['to_hit']['dl']]
    losses=[r['symbol'] for r in details if any(v and not r['to_hit'][k] for k,v in r['from_hit'].items())]
    with (HERE/(role+'-旧外沿保护门禁.json')).open('x') as f:
        json.dump(dict(before=before,after=after,gains=gains,losses=losses,
                       changes=details,actual=got),f,ensure_ascii=False,allow_nan=False,indent=2)
    print(role,before['dl_hit'],after['dl_hit'],'gain',gains,'loss',losses,flush=True)


if __name__=='__main__':
    job=sys.argv[1]
    if job=='prepare':
        develop()
    elif job in ('development','validation'):
        verify(job)
    else:
        raise ValueError(job)
