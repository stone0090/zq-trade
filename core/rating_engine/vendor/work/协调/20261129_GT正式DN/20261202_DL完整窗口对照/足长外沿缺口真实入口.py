"""Verify one early launch from full market history and rate its original prefix."""
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
import json
from pathlib import Path

from 足长外沿后的缺口承接 import HERE, released_first
from 早期DL入力取证 import BASE, upstream
from 已验研究基线 import accepted
from 尾段形态初判候选 import automatic, result
from 旧突破候选回归验收 import check_before
from scripts.v3_benchmark.modular_v5.contracts import Context,digest
from scripts.v3_benchmark.modular_v5.facts import plain


def compared(chart, source, stored=None):
    upstream.cold.__globals__['weights']()
    w=upstream.clock.runtime()
    with w.deps.threadpool_limits(limits=1):
        full,before=automatic(chart)
        assert full==source
        if stored is not None:
            check_before(stored,before)
        point=result(before)
        at,side,_,dl=point
        nomination=released_first(chart['bars'],at,side)
        if dl!='S' or not nomination:
            return dict(source=source,before=before,after=before,stage=None)
        early=(nomination['at'],side)
        menu=w.ty.engine.menu(chart)
        if not any(tuple(v[:2])==early for v in menu['coords']):
            return dict(source=source,before=before,after=before,stage='not_in_market_pool')
        prefix=Context.freeze(chart,*early).dataset
        fixed=w.deps.at(w.ty.bank,chart,menu,early)
        assert BASE.points(fixed)==(*early,digest(prefix))
        if fixed['grades']['dl']!='S':
            return dict(source=source,before=before,after=before,stage='independent_early_DL_C')
        full_output=w.rate(chart,w.ty.sf.rate(chart,fixed))
        if result(full_output)!=(*early,digest(prefix),'S'):
            return dict(source=source,before=before,after=before,stage='later_fixed_grade_changed')
        return plain(dict(source=source,before=before,after=full_output,stage='reconstructed_earlier_grade',
                          proof=nomination))


def main():
    known,old=accepted('development')
    shortlisted=[]
    for r in known:
        v=old[r['id']]['prediction']
        if v['grades']['dl']=='S' and released_first(r['dataset']['bars'],v['bar'],v['direction']):
            shortlisted.append(r)
    assert shortlisted
    updated={}
    details=[]
    with ProcessPoolExecutor(min(4,len(shortlisted)),max_tasks_per_child=1) as pool:
        outcomes=pool.map(compared,(r['dataset'] for r in shortlisted),(r['input_sha'] for r in shortlisted),
                          (old[r['id']] for r in shortlisted))
        for r,res in zip(shortlisted,outcomes,strict=True):
            a,b=result(res['before']),result(res['after'])
            if a!=b:
                updated[r['id']]=res['after']
            details.append(dict(id=r['id'],symbol=r['dataset']['symbol'],before=a,after=b,
                                opportunity=[v['prediction']['group'] for v in (res['before'],res['after'])],
                                evidence=res))
    score=BASE.scope_score(known,old,old|updated)
    out=HERE/'足长外沿缺口真实入口预检.json'
    with out.open('x') as f:
        json.dump(dict(score=score,rows=details,summary=dict(n=len(known),shortlist=len(shortlisted),
            gains=len(score['all']['gains']),losses=len(score['all']['losses'])),
            code=sha256(Path(__file__).read_bytes()).hexdigest()),f,
            ensure_ascii=False,allow_nan=False,indent=2)
    for r in details:
        print(r['symbol'],r['before'],r['after'],r['opportunity'],r['evidence']['stage'])
    s=score['all']
    print(s['before']['dl_hit'],s['after']['dl_hit'],len(s['gains']),len(s['losses']),flush=True)


if __name__=='__main__':
    main()
