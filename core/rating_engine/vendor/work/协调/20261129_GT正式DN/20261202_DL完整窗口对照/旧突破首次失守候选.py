"""An already invalidated release cannot claim a new terminal event later."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import sys
from unittest.mock import patch

from 收线右侧时间对照 import HERE, FILES, inputs
from 已验研究基线 import accepted, receipt, CACHE, LOCK as PRIOR
from DL模块评测 import upstream
from 早期DL入力取证 import BASE
from 尾段形态初判候选 import automatic, result
from scripts.v3_benchmark.modular_v5.contracts import digest
from scripts.v3_benchmark.modular_v5.facts import plain

LOCK=HERE/'旧突破首次失守冻结.json'
TRACE=HERE/'自动收线经过.json'


def read(path):
    return json.loads(path.read_text())


def checksum(path):
    return sha256(path.read_bytes()).hexdigest()


def write(path, data):
    with path.open('x') as f:
        json.dump(data,f,ensure_ascii=False,allow_nan=False,indent=2)


def stamp():
    files=(Path(__file__).resolve(),TRACE,PRIOR,CACHE)
    return {str(p):checksum(p) for p in files}


def screen(row):
    worker=upstream.clock.runtime()
    from 固定候选至95阶段的入口与DL import returned
    chart=row['chart']
    with worker.deps.threadpool_limits(limits=1):
        menu=worker.ty.engine.menu(chart)
        assert menu['sha']==digest(chart)==row['source']
        coords=menu['coords']
        terminal=len(chart['bars'])-1
        found={}
        for s in ('long','short'):
            picks,events=returned(chart['bars'],terminal,s,coords)
            if picks['new_close']!=picks['new_close_first']:
                found[s]=dict(ordinary=picks['new_close'],first_failure=picks['new_close_first'],
                              events=events)
    return plain(found)


def cold(row):
    upstream.cold.__globals__['weights']()
    upstream.clock.runtime()
    import 固定候选至95阶段的入口与DL as route
    chart=row['chart']
    target_sha=row['source']
    original=route.returned
    seen=[]
    sha,before=automatic(chart)
    assert sha==target_sha

    def time_order(bars, t, side, coords):
        options,evidence=original(bars,t,side,coords)
        first=options['new_close_first']
        latest=options['new_close']
        if first==latest:
            return options,evidence
        seen.append(dict(at=t,side=side,ordinary=latest,first=first))
        return {**options,'new_close':first},evidence

    with patch.object(route,'returned',time_order):
        trial_sha,trial=automatic(chart)
    assert sha==trial_sha and seen
    return plain(dict(sha=sha,before=before,after=trial,evidence=seen))


def candidates(rows):
    with ProcessPoolExecutor(min(6,len(rows))) as pool:
        replies=pool.map(screen,rows)
        return [(r,v) for r,v in zip(rows,replies,strict=True) if v]


def one_each(rows):
    if not rows:
        return {}
    with ProcessPoolExecutor(min(4,len(rows)),max_tasks_per_child=1) as pool:
        return {r['id']:x for r,x in zip(rows,pool.map(cold,rows),strict=True)}


def supplement():
    rows=[r for r in inputs() if r['scope']!='development']
    active=candidates(rows)
    checked=one_each([r for r,_ in active])
    grades=Counter()
    outputs=[]
    for r in rows:
        chart=r['chart']
        target=(*r['label'][:2], r['label'][-1])
        grades['n']+=1
        # Score a possible effect only where both automatic arms were
        # built afresh under identical market bytes.
        if r['id'] not in checked:
            continue
        actual=checked[r['id']]
        points=[result(actual[k]) for k in ('before','after')]
        a,b=(p[:2]+(p[-1],) for p in points)
        x,y=(p[:2]==target[:2] for p in (a,b))
        grades['screened_positive']+=1
        grades['strict_gain']+=a!=target==b
        grades['strict_loss']+=a==target!=b
        grades['entry_gain']+=not x and y
        grades['entry_loss']+=x and not y
        outputs.append(dict(id=r['id'],symbol=chart['symbol'],expected=target,before=a,after=b,
                            clock_trace=actual['evidence']))
    write(HERE/'旧突破首次失守补证.json',
          dict(lock=checksum(LOCK),report=grades,rows=outputs))
    print(dict(grades),flush=True)
    for r in outputs:
        print(r['symbol'],r['expected'],r['before'],r['after'],flush=True)


def official(role):
    if role=='validation':
        dev=read(HERE/'development-旧突破首次失守验收.json')
        aux=read(HERE/'旧突破首次失守补证.json')
        assert dev['lock']==aux['lock']==checksum(LOCK)
        assert dev['accepted'] and aux['report']['strict_gain']>0 and not aux['report']['strict_loss']
    cases,old=accepted(role)
    rows=[dict(id=r['id'],chart=r['dataset'],source=r['input_sha']) for r in cases]
    active=candidates(rows)
    checked=one_each([r for r,_ in active])
    changed={}
    events=[] if role=='development' else None
    for r,nomination in active:
        ident=r['id']
        run=checked[ident]
        assert run['sha']==r['source']
        assert all(old[ident][k]==run['before'][k] for k in BASE.PUBLIC)
        adjusted={k:run['after'][k] for k in BASE.PUBLIC}
        if any(adjusted[k]!=old[ident][k] for k in BASE.PUBLIC):
            changed[ident]=adjusted
        if events is not None:
            events.append(dict(symbol=r['chart']['symbol'],nomination=nomination,
                               old=result(run['before']),new=result(run['after'])))
    score=BASE.scope_score(cases,old,old|changed)
    passed=not any(v['losses'] for v in score.values())
    for group in score.values():
        group['gain_count']=len(group['gains'])
        group['loss_count']=len(group['losses'])
        if role=='validation':
            del group['gains'],group['losses']
    current=score['all']
    write(HERE/(role+'-旧突破首次失守验收.json'),dict(lock=checksum(LOCK),scanned=len(rows),
        shortlisted=len(active),changed=len(changed),base=checksum(receipt(role)),
        accepted=passed,score=score,events=events))
    if role=='validation' and passed and current['gain_count']:
        write(HERE/'旧突破首次失守已验更新.json',dict(locked=checksum(LOCK),updated=changed))
    print(role,passed,len(active),len(changed),current['before']['dl_hit'],
          current['after']['dl_hit'],current['gain_count'],current['loss_count'],flush=True)


if __name__=='__main__':
    task=sys.argv[1]
    if task=='lock':
        assert len(read(TRACE)['rows'])==12
        write(LOCK,stamp())
    else:
        assert read(LOCK)==stamp()
        if task=='supplement':
            supplement()
        else:
            assert task in ('development','validation')
            official(task)
