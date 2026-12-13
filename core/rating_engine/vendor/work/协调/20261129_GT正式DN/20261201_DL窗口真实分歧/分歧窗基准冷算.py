"""Reproduce the established research lane and the separate fixed-entry DL grade."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
import json
import sys

from 分歧窗口取证 import HERE, upstream
sys.path.insert(0,str(HERE.parent/'20261201_DL双次收线'))
from 重启短窗候选 import BASE, warm, read


def digest(p):
    return sha256(p.read_bytes()).hexdigest()


def cases():
    p=HERE/'分歧窗裸图输入.json'
    refs=read(HERE/'分歧窗人工冻结.json')
    assert digest(p)==refs['source_sha']==read(HERE/'分歧窗取证目录.json')['source_sha']
    assert digest(HERE/'分歧窗人工复核.md')==refs['notes_sha']
    for row in read(p):
        ref=refs['entries'][row['symbol']]
        assert ref['at']==row['at'] and ref['side']==row['side']
        yield row|dict(reference=ref)


def score(row):
    chart=row['full']
    out=upstream.check(chart,False)
    old=out['after']
    shift=warm(chart,old)
    state=shift['output'] if shift else old
    live=state['prediction']
    w=upstream.clock.runtime()
    at,side=(row[k] for k in ('at','side'))
    refsha=w.deps.digest(w.deps.Context.freeze(chart,at,side).dataset)
    assert refsha==row['prefix']['sha256']
    same=BASE.points(live)==(at,side,refsha)
    with w.deps.threadpool_limits(limits=1):
        menu=w.ty.engine.menu(chart)
        offered=(at,side) in {tuple(x[:2]) for x in menu['coords']}
        value=live if same else w.deps.at(w.ty.bank,chart,menu,(at,side)) if offered else None
    if value:
        assert BASE.points(value)==(at,side,refsha)
    result=dict(symbol=row['symbol'],entry=(at,side,refsha),reference=row['reference'],
                auto=(*BASE.points(live),live['grades']['dl']),fixed=value['grades']['dl'] if value else None,
                offered=offered,same_entry=same,sha=out['sha'])
    return result


def main():
    rows=list(cases())
    tally=Counter()
    results=[]
    with ProcessPoolExecutor(min(6,len(rows))) as ex:
        for r in ex.map(score,rows):
            tally['all']+=1
            grade=r['reference']['grade']
            if grade is not None:
                tally['scored']+=1
                tally['same_entry']+=r['same_entry']
                tally['auto_correct']+=r['same_entry'] and r['auto'][-1]==grade
                if r['fixed'] is not None:
                    tally['fixed_denominator']+=1
                    tally['fixed_correct']+=r['fixed']==grade
            results.append(r)
            print(r['symbol'],grade,r['auto'][:2],r['auto'][-1],r['fixed'],r['same_entry'],flush=True)
    with (HERE/'分歧窗基准冷算.json').open('x') as f:
        json.dump(dict(tally=dict(tally),rows=results),f,ensure_ascii=False,allow_nan=False,indent=2)
    print(dict(tally),flush=True)


if __name__=='__main__':
    main()
