"""Read the first real DL model at each independently annotated fixed entry."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path

from 同段归属区间监督 import SOURCES
from 新来源实际森林入参 import measure
from 旧突破候选回归验收 import read,write

HERE=Path(__file__).resolve().parent


def sources():
    for folder in SOURCES:
        if folder.name!='同段起点第三来源':
            continue
        references={v['id']:v for v in read(folder/'起点区间人工参考.json')['rows']}
        for raw in read(folder/'行情输入.json'):
            chart=raw['prefix']['dataset']
            h=raw['prefix']['sha256']
            gold=references[h]
            if gold['grade']=='U':
                continue
            assert gold['point']==[raw['at'],raw['side']]
            yield dict(id=h,chart=chart,point=tuple(gold['point']),market=raw['market'],
                       symbol=raw['symbol'],grade=gold['grade'],role=folder.name)


def main():
    rows=list(sources())
    assert len(rows)==17
    with ProcessPoolExecutor(min(6,len(rows)),mp_context=get_context('spawn')) as workers:
        found=list(workers.map(measure,rows))
    stats=Counter(n=len(found))
    for r in found:
        stage=r['stage']
        gold=r['grade']
        stats.update(right=stage==gold,under=stage=='C' and gold=='S',
                     over=stage=='S' and gold=='C')
        print(r['symbol'],gold,stage,round(r['combined'],4),flush=True)
    write(HERE/'新起点区间实际初判.json',dict(rows=found,stats=stats))
    print(dict(stats),flush=True)


if __name__=='__main__':
    main()
