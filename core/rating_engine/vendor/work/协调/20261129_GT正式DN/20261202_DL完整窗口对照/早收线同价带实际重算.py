"""Reconstruct a previously qualified same-band launch after checking the daily veto."""
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

from 同价带先破与重复确认 import HERE, BASE, accepted, automatic, evidence, screen, upstream
from 尾段形态初判候选 import result
from 旧突破候选回归验收 import read,write,check_before
from scripts.v3_benchmark.modular_v5.contracts import Context,digest
from scripts.v3_benchmark.modular_v5.facts import plain

PRECHECK=HERE/'同价带先破与重复确认预检.json'


def cold(task):
    row, nomination = task
    upstream.cold.__globals__['weights']()
    w=upstream.clock.runtime()
    from 未完成外沿试探的研究入口 import fixed
    chart=row['chart'];source=row['source']
    sha,original=automatic(chart)
    assert sha==source
    old=result(original)
    if old!=(*row['point'],'S'):
        return plain(dict(sha=sha,before=original,after=original,stage='baseline_clock_changed'))
    target=nomination['at'],old[1]
    stamp=nomination['sha']
    assert digest(Context.freeze(chart,*target).dataset)==stamp
    original_market=fixed.market_veto
    activated=[]

    def consensus(ctx,spans,counts,band,model,arm):
        if ctx.side!=target[1] or digest(ctx.dataset)!=stamp:
            return original_market(ctx,spans,counts,band,model,arm)
        forecast,proof=evidence(original_market,ctx,spans,counts,band,model,arm)
        if not proof or proof['stable']:
            return forecast
        if proof['quotes']!=nomination['band']:
            raise ValueError('Quote object mismatch in actual grade at earlier coordinate')
        activated.append(proof)
        return dict(forecast,apply=False)

    with w.deps.threadpool_limits(limits=1):
        menu=w.ty.engine.menu(chart)
        with patch.object(fixed,'market_veto',consensus):
            grades=w.deps.at(w.ty.bank,chart,menu,target)
        assert BASE.points(grades)==(*target,stamp)
        if not activated or grades['grades']['dl']!='S':
            return plain(dict(sha=sha,before=original,after=original,
                              stage='no_natural_grade_recovery',counterfactual=grades['grades']['dl']))
        revised=w.rate(chart,w.ty.sf.rate(chart,grades))
        if result(revised)!=(*target,stamp,'S'):
            return plain(dict(sha=sha,before=original,after=original,stage='blocked_after_recovery'))
    return plain(dict(sha=sha,before=original,after=revised,stage='same_band_proven_and_rescored',
                      evidence=activated,nomination=nomination))


def proposals(pretested):
    return [p for p in pretested['pairs'] if p['same_parent'] and
            p['daily'] and not p['daily']['stable']]


def main():
    rows,old=accepted('development')
    pre=read(PRECHECK)
    choices={r['id']:proposals(r) for r in pre['rows'] if r['scope']=='development'}
    work=[]
    for r in rows:
        p=choices.get(r['id'])
        if p and len(p)==1:
            work.append((dict(id=r['id'],chart=r['dataset'],source=r['input_sha'],
                              point=BASE.points(old[r['id']]['prediction'])),p[0]))
    assert work
    changes={}
    details=[]
    with ProcessPoolExecutor(4,max_tasks_per_child=1) as pool:
        for (asked,_),v in zip(work,pool.map(cold,work),strict=True):
            check_before(old[asked['id']],v['before'])
            if result(v['before'])!=result(v['after']):
                changes[asked['id']]=v['after']
            details.append(dict(symbol=asked['chart']['symbol'],proof=v))
    stats=BASE.scope_score(rows,old,old|changes)
    s=stats['all']
    write(HERE/'早收线同价带完整预检.json',dict(stats=stats,rows=details,
          code=sha256(Path(__file__).read_bytes()).hexdigest()))
    print('actual training',s['before']['dl_hit'],s['after']['dl_hit'],
          len(s['gains']),len(s['losses']),flush=True)
    for r in details:
        v=r['proof']
        print(r['symbol'],result(v['before']),result(v['after']),v['stage'],
              v['before']['prediction']['group'],v['after']['prediction']['group'],flush=True)


if __name__=='__main__':
    main()
