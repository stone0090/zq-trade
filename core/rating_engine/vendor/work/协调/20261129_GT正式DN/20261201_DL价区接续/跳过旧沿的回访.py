"""Test whether all prior edge witnesses were skipped rather than crossed by the body."""
from concurrent.futures import ProcessPoolExecutor
import json
import sys

from 本轮基线 import BASE,FOLLOW,HERE,extra,expected,points,previous,read
from 久离后回访 import facts
from 久离后回访实际门禁 import proof as prior


def observe(bars, end, at, side):
    reset=facts(bars,end)
    if not reset:
        return None
    existing=prior(bars,at,side,reset)
    old=existing['protected']
    if not old or not all(r['outside_at_incumbent_open'] for r in old):
        return None
    return dict(reset=reset,skipped=old)


def collect():
    rows,outputs=previous('development')
    for r in rows:
        p=outputs[r['id']]['prediction']
        doc=read(BASE/'development-实际结构'/f"{r['id']}.json")
        assert points(doc['live'])==points(p)
        reference=expected(doc['truth'])
        yield dict(id=r['id'],symbol=r['dataset']['symbol'],dataset=r['dataset'],role='development',
                   recorded=reference[-1],aligned=points(p)==reference[:3],p=points(p),
                   grade=p['grades']['dl'],end=doc['auto']['end'])
    yield from extra()


def evaluate(rows):
    sys.path.insert(0,str(FOLLOW))
    from 同段换层候选 import runtime
    runtime()
    out=[]
    for r in rows:
        at,s,_=r['p']
        if r['grade']!='S':
            continue
        evidence=observe(r['dataset']['bars'],r['end'],at,s)
        if evidence:
            out.append({k:r[k] for k in ('id','symbol','role','aligned','recorded','grade')}|
                       dict(proof=evidence))
    return out


def main():
    rows=list(collect())
    with ProcessPoolExecutor(2) as pool:
        observed=sum(pool.map(evaluate,(rows[::2],rows[1::2])),[])
    with (HERE/'跳过旧沿预检.json').open('x') as f:
        json.dump(observed,f,ensure_ascii=False,allow_nan=False,indent=2)
    print([(r['symbol'],r['role'],r['recorded'],r['aligned']) for r in observed],flush=True)


if __name__=='__main__':
    main()
