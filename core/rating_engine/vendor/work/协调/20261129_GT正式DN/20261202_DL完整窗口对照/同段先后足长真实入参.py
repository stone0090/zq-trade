"""Compare the early DL input of one annotated balance before and after 90 hours."""
from collections import Counter,defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed
from hashlib import sha256
import json
from multiprocessing import get_context
from pathlib import Path

from 新来源实际森林入参 import measure
from 窗口对照输入 import DOCUMENTED, source_rows
from scripts.v3_benchmark.modular_v5.contracts import Context,digest
from v3_entry_events import measure_entry

HERE=Path(__file__).resolve().parent
LENGTHS=(78,102)


def cases():
    for r in source_rows():
        if r['role']!='development' or r['expected']!='S' or not r['qualified']:
            continue
        a,b=r['reference_window']
        _,side,_=r['target']
        chart=r['chart']
        bars=chart['bars']
        if a<35 or b-a+1<108:
            continue
        pairs=[]
        for length in LENGTHS:
            for t in range(a+length,a+length+3):
                e=t-int(measure_entry(bars[:t+1],side)['proposal_bars'])
                if e-a+1!=length:
                    continue
                prefix=Context.freeze(chart,t,side).dataset
                pairs.append(dict(id=digest(prefix),chart=prefix,point=(t,side),source=r['id'],
                     length=length,role='same_confirmed_state',symbol=r['symbol'],market=chart['market'],
                     truth='S' if length>=90 else 'C',same_structure=(a,e)))
                break
        if len(pairs)==2:
            yield from pairs


def main():
    queue=list(cases())
    assert len(queue)==46
    folder=HERE/'同段足长先后入参'
    folder.mkdir(exist_ok=True)
    ready=[r for r in queue if not (folder/(r['id']+'.json')).exists()]
    if ready:
        with ProcessPoolExecutor(min(6,len(ready)),mp_context=get_context('spawn')) as pool:
            jobs=[pool.submit(measure,r) for r in ready]
            for result in as_completed(jobs):
                r=result.result()
                with (folder/(r['id']+'.json')).open('x') as f:
                    json.dump(r,f,ensure_ascii=False,allow_nan=False)
                print(r['symbol'],r['length'],r['stage'],flush=True)
    counts=defaultdict(Counter)
    pairs=defaultdict(dict)
    for r in queue:
        obs=json.loads((folder/(r['id']+'.json')).read_bytes())
        pairs[r['source']][r['length']]=obs
    rows=[]
    for source,p in pairs.items():
        first=p[LENGTHS[0]]
        latter=p[LENGTHS[1]]
        a,b=(r['stage'] for r in (first,latter))
        scope=counts[first['market']]
        scope.update(n=1,correct_both=(a,b)==('C','S'),early_correct=a=='C',late_correct=b=='S',
                     nondecreasing=first['combined']<=latter['combined'],
                     early_overcount=sum(first['features'][first['keys'].index(k)]>=90
                       for k in ('v3_count','w32_count','w64_count','w96_count'))>0)
        rows.append(dict(source=source,symbol=first['symbol'],market=first['market'],
                         fixed_stages=[a,b],head_probability=[first['combined'],latter['combined']],
                         supplied_spans=[first['same_structure'],latter['same_structure']]))
    with (HERE/'同段先后足长真实输入对照.json').open('x') as f:
        json.dump(dict(counts=counts,pairs=rows,code=sha256(Path(__file__).read_bytes()).hexdigest(),
                       origin=sha256(DOCUMENTED.read_bytes()).hexdigest(),
                       inputs=sha256(Path(measure.__code__.co_filename).read_bytes()).hexdigest()),
                  f,ensure_ascii=False,allow_nan=False,indent=2)
    print({k:dict(v) for k,v in counts.items()},flush=True)


if __name__=='__main__':
    main()
