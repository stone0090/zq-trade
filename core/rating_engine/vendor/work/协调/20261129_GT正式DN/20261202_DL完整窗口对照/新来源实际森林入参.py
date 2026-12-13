"""Read the actual first DL model's inputs for independent raw-chart controls."""
from concurrent.futures import ProcessPoolExecutor, as_completed
from hashlib import sha256
from multiprocessing import get_context
import json
from pathlib import Path
from unittest.mock import patch

import numpy as np

from 完整窗口介入 import upstream
from scripts.v3_benchmark.modular_v5.dl_feature_scope import schema
from scripts.v3_benchmark.modular_v5.contracts import digest

HERE = Path(__file__).resolve().parent
SOURCES=('整理归属新图','过长分歧新图','港股独立宽窄图','港股双侧足长新图','来路谷底独立样本')


class Observed(Exception):
    pass


def market_sources():
    for group in SOURCES:
        folder=HERE/group
        raw=json.loads((folder/'行情输入.json').read_bytes())
        mf='人工参考冻结.json' if group=='过长分歧新图' else '人工逐例参考.json'
        expected=json.loads((folder/mf).read_bytes())['rows']
        study={r['prefix']['sha256']:r for r in raw}
        for r in expected:
            if r['grade'] is None:
                continue
            key=r.get('id',r.get('sha'))
            if key is None:
                raise ValueError('Missing frozen label ID')
            item=study[key]
            point=r.get('point') or (r['at'],r['side'])
            assert list(point)==[item['at'],item['side']]
            chart=item['prefix']['dataset']
            yield dict(id=key,chart=chart,point=point,truth=r['grade'],
                       symbol=item['symbol'],market=item['market'],role=group)


def measure(row):
    # Manual labels are used only in the paired comparison after measuring.
    at,side=row['point']
    chart=row['chart']
    assert row['id']==digest(chart)
    upstream.cold.__globals__['weights']()
    w=upstream.clock.runtime()
    from 固定行情入口的六维输出 import joint

    saved={}

    def identify(record,heads,dl_override=None):
        assert record['sha']==row['id'] and dl_override is None
        keys=schema(heads['features'])
        x=np.asarray(record['vector'],dtype=np.float32)
        assert len(keys)==len(x) and np.isfinite(x).all()
        old=heads['grades']['dl']
        pos=list(old.classes_).index('S')
        p_all=float(old.predict_proba([x])[0,pos])
        p_old=float(old.old.predict_proba([x])[0,list(old.old.classes_).index('S')])
        p_new=float(old.new.predict_proba([x])[0,list(old.new.classes_).index('S')])
        counts=[x[keys.index(k)] for k in ('v3_count','w32_count','w64_count','w96_count')]
        rate='S' if p_all>.5 and max(counts)>=90 else 'C'
        saved.update(keys=list(keys),features=x.tolist(),stage=rate,
                     old_prob=p_old,new_prob=p_new,combined=p_all)
        raise Observed

    with w.deps.threadpool_limits(limits=1):
        menu=w.ty.engine.menu(chart)
        with patch.object(joint,'score_entry',identify):
            try:
                w.deps.at(w.ty.bank,chart,menu,(at,side))
            except Observed:
                pass
    assert saved
    return {k:v for k,v in row.items() if k!='chart'}|saved


def main():
    queue=list(market_sources())
    dest=HERE/'新来源早期真实输入'
    dest.mkdir(exist_ok=True)
    queue=[r for r in queue if not (dest/(r['id']+'.json')).is_file()]
    if queue:
        with ProcessPoolExecutor(min(6,len(queue)),mp_context=get_context("spawn")) as pool:
            jobs=[pool.submit(measure,r) for r in queue]
            for done in as_completed(jobs):
                row=done.result()
                file=dest/(row['id']+'.json')
                with file.open('x') as f:
                    json.dump(row,f,ensure_ascii=False,allow_nan=False)
                print(row['role'],row['symbol'],row['stage'],row['truth'],flush=True)
    rows=[json.loads((dest/(r['id']+'.json')).read_bytes()) for r in market_sources()]
    with (HERE/'新来源早期真实输入.json').open('x') as f:
        json.dump(dict(rows=rows,code=sha256(Path(__file__).read_bytes()).hexdigest()),
                  f,ensure_ascii=False,allow_nan=False,indent=2)
    print('captured',len(rows),flush=True)


if __name__=='__main__':
    main()
