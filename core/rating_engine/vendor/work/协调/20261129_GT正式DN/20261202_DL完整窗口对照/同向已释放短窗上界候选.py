"""Limit the current accumulation after a completed, retained same-side release."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import sys

from 前次释放与当前分段 import HERE, FRESH, SOURCE, arrangements, measure_entry
from 已验研究基线 import accepted, receipt, CACHE, LOCK as PREVIOUS
from DL模块评测 import upstream
from 早期DL入力取证 import BASE
from 尾段形态初判候选 import automatic, result
from 旧突破候选回归验收 import check_before
from scripts.v3_benchmark.modular_v5.contracts import Context,digest
from scripts.v3_benchmark.modular_v5.facts import plain

PRECHECK=HERE/'同向前次已完成释放预检.json'
LOCK=HERE/'同向已释放短窗上界冻结.json'


def read(path):
    return json.loads(path.read_text())


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def write(path,data):
    with path.open('x') as f:
        json.dump(data,f,ensure_ascii=False,allow_nan=False,indent=2)


def observed(bars,side):
    sign=1 if side=='long' else -1
    field='High' if side=='long' else 'Low'
    opening=[sign*b['Open'] for b in bars]
    closing=[sign*b['Close'] for b in bars]
    extremes=[sign*b[field] for b in bars]
    end=len(bars)-1-int(measure_entry(bars,side)['proposal_bars'])
    for prior in range(max(90,end-88),end-1):
        rail=max(extremes[prior-90:prior])
        initial=closing[prior]
        if not closing[prior-1]<=rail<initial or initial<=opening[prior] or closing[-1]<=rail:
            continue
        bodies=list(zip(opening[prior+1:end+1],closing[prior+1:end+1],strict=True))
        if any(last<=rail or (first+last)/2<=rail for first,last in bodies):
            continue
        full=[min(first,last)>initial for first,last in bodies]
        pair=next((i+prior+1 for i,(a,b) in enumerate(zip(full,full[1:])) if a and b),None)
        if pair is not None:
            yield dict(prior_close=prior,old_edge=sign*rail,trigger_close=sign*initial,
                       completed_bodies=[pair,pair+1],prelaunch_right=end,
                       remaining_upper_bound=end-prior)


def qualified(chart,at,side,grade):
    if grade!='S' or side not in ('long','short'):
        return None
    events=list(observed(chart['bars'][:at+1],side))
    if not events:
        return None
    proof=events[-1]
    assert 0<=proof['remaining_upper_bound']<90
    return proof


def audit():
    found=[]
    tally=Counter()
    for row in arrangements():
        role='training' if row['role']=='development' else 'fresh-fixed' if row['role']=='fresh-fixed' else 'earlier-supplement'
        tally[role+'/n']+=1
        proposals=list(observed(row['bars'],row['side'])) if row['prior']=='S' else []
        if proposals:
            tally[role+'/gain' if row['truth']=='C' else role+'/loss']+=1
            found.append({k:row[k] for k in ('id','role','symbol','truth','side','at')}|dict(proofs=proposals))
    write(PRECHECK,dict(source=sha(SOURCE),test=sha(Path(__file__)),counts=tally,rows=found))
    print(dict(tally),flush=True)


def lock_content():
    paths=(Path(__file__),HERE/'前次释放与当前分段.py',HERE/'旧突破候选回归验收.py',PREVIOUS,
           CACHE,PRECHECK,SOURCE,FRESH/'人工逐例参考.json')
    return {str(x):sha(x) for x in paths}


def regrade(w,chart,at,side,expected_sha):
    with w.deps.threadpool_limits(limits=1):
        menu=w.ty.engine.menu(chart)
        grade=w.deps.at(w.ty.bank,chart,menu,(at,side),'C')
        assert BASE.points(grade)==(at,side,expected_sha)
        changed=w.rate(chart,w.ty.sf.rate(chart,grade))
    assert result(changed)==(at,side,expected_sha,'C')
    return changed


def cold(row):
    upstream.cold.__globals__['weights']()
    w=upstream.clock.runtime()
    chart=row['chart']
    source,before=automatic(chart)
    assert source==digest(chart)
    at,side,entry,dl=result(before)
    proof=qualified(chart,at,side,dl)
    latter=regrade(w,chart,at,side,entry) if proof else before
    fixed={}
    if row.get('fixed'):
        k,d,h,g=row['fixed']
        assert digest(Context.freeze(chart,k,d).dataset)==h
        condition=qualified(chart,k,d,'S')
        fixed=dict(before=g,after=result(regrade(w,chart,k,d,h))[-1] if condition and g=='S' else g,
                   proof=condition)
    return plain(dict(sha=source,before=before,after=latter,proof=proof,fixed=fixed))


def parallel(work):
    if not work:
        return []
    with ProcessPoolExecutor(min(6,len(work)),max_tasks_per_child=1) as pool:
        return list(pool.map(cold,work))


def supplements():
    charts={r['prefix']['sha256']:r['prefix']['dataset'] for r in read(FRESH/'行情输入.json')}
    archive=read(SOURCE)['rows']
    work=[]
    for r in archive:
        ident=r['input_sha']
        old=r['automatic']
        condition=qualified(charts[ident],old[0],old[1],old[-1])
        at,side,source,truth=r['reference']
        fixed=qualified(charts[ident],at,side,r['geometry_grade'])
        if condition or fixed:
            work.append(dict(id=ident,chart=charts[ident],fixed=[at,side,source,r['geometry_grade']]))
    changes=dict(zip((r['id'] for r in work),parallel(work),strict=True))
    stats=Counter()
    out=[]
    for r in archive:
        wanted=r['reference']
        old=r['automatic']
        active=changes.get(r['input_sha'])
        new=old
        fixed=r['geometry_grade']
        if active:
            assert list(result(active['before']))==old
            new=result(active['after'])
            fixed=active['fixed']['after']
        stats['given/n']+=1
        stats['given/before']+=r['geometry_grade']==wanted[-1]
        stats['given/after']+=fixed==wanted[-1]
        stats['given/gain']+=fixed==wanted[-1]!=r['geometry_grade']
        stats['given/loss']+=fixed!=wanted[-1]==r['geometry_grade']
        if tuple(old[:3])==tuple(wanted[:3]):
            stats['same_automatic/n']+=1
            stats['same_automatic/gain']+=new[-1]==wanted[-1]!=old[-1]
            stats['same_automatic/loss']+=new[-1]!=wanted[-1]==old[-1]
        if r['unique_auto']:
            stats['strict/n']+=1
            stats['strict/before']+=tuple(old)==tuple(wanted)
            stats['strict/after']+=tuple(new)==tuple(wanted)
        out.append(dict(symbol=r['symbol'],reference=wanted,
                        old=old,new=new,given=[r['geometry_grade'],fixed],
                        proof=active['proof'] if active else None,
                        fixed_proof=active['fixed']['proof'] if active else None))
    write(HERE/'同向已释放短窗完整补证.json',dict(lock=sha(LOCK),counts=stats,rows=out))
    print(dict(stats),flush=True)


def official(role):
    sealed=sha(LOCK)
    if role=='validation':
        dev=read(HERE/'development-同向已释放短窗验收.json')
        aux=read(HERE/'同向已释放短窗完整补证.json')
        assert dev['lock']==aux['lock']==sealed and dev['accepted']
        stats=aux['counts']
        assert stats['same_automatic/gain']>0 and not stats['same_automatic/loss']
        assert stats['given/gain']>0 and not stats['given/loss']
    rows,old=accepted(role)
    selected=[]
    for r in rows:
        v=result(old[r['id']])
        if qualified(r['dataset'],*v[:2],v[-1]):
            selected.append(dict(id=r['id'],chart=r['dataset'],source=r['input_sha']))
    changed={}
    for row,data in zip(selected,parallel(selected),strict=True):
        ident=row['id']
        assert data['sha']==row['source'] and data['proof']
        check_before(old[ident],data['before'])
        changed[ident]={f:data['after'][f] for f in BASE.PUBLIC}
    score=BASE.scope_score(rows,old,old|changed)
    passed=not any(r['losses'] for r in score.values())
    for v in score.values():
        v['gain_count']=len(v['gains'])
        v['loss_count']=len(v['losses'])
        if role=='validation':
            del v['gains'],v['losses']
    write(HERE/(role+'-同向已释放短窗验收.json'),dict(lock=sealed,accepted=passed,
          baseline=sha(receipt(role)),n=len(rows),changed=len(changed),score=score))
    all_=score['all']
    if role=='validation' and passed and all_['gain_count']:
        write(HERE/'同向已释放短窗已验更新.json',dict(lock=sealed,updated=changed))
    print(role,passed,len(changed),all_['before']['dl_hit'],all_['after']['dl_hit'],
          all_['gain_count'],all_['loss_count'],flush=True)


if __name__=='__main__':
    mode=sys.argv[1]
    if mode=='precheck':
        audit()
    elif mode=='lock':
        p=read(PRECHECK)
        assert p['test']==sha(Path(__file__)) and p['source']==sha(SOURCE)
        assert not p['counts'].get('training/loss') and p['counts']['fresh-fixed/gain']>=2
        write(LOCK,lock_content())
    else:
        assert read(LOCK)==lock_content()
        if mode=='supplement':
            supplements()
        else:
            assert mode in ('development','validation')
            official(mode)
