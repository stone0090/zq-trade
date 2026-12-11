"""Prove current market producer matches all115 retained proposal frames."""
import argparse,hashlib
from pathlib import Path
from collections import Counter
import numpy as np
from .audit import read,save
from .contracts import Context,digest
from .parent_market_pool import ParentMarketPool


def run(study,source,out):
    dest=out/'公共父窗候选仅行情生产器';spec=read(dest/'spec.json')
    for p,h in spec['frozen_sha256'].items():assert hashlib.sha256(Path(p).read_bytes()).hexdigest()==h,p
    observed=read(out/'父窗当前候选与排序核验/original_candidate_features.json');frames={r['n']:r for r in read(out/'父窗重复反应候选/market_candidates.json')};market=read(source/'读图行情.json');producer=ParentMarketPool();checks=Counter();records={}
    for row in observed:
        n=row['n'];f=frames[n];ctx=Context.freeze(market[str(n)],f['at'],f['side']);assert digest(ctx.dataset)==f['input_sha']==row['input_sha'];r=producer.produce(ctx);assert r.status=='measured' and r.facts['raw_main']==f['main'];a=r.facts['candidates'];b=row['candidates'];assert [v['span'] for v in a]==[v['span'] for v in b],n;np.testing.assert_array_equal([v['features22'] for v in a],[v['features'] for v in b]);checks['market_pool_frames_exact']+=1;checks['all6273_candidate_vectors_exact']+=len(a);records[str(n)]=r.__dict__
        if len(records)%20==0:print('market parent pool',len(records),'/115',flush=True)
    save(dest/'market_pool_receipts.json',dict(records=records,scope='Exactly closed market data only; historical clocks used by collector, no GT parent/grade inputs to producer.'));save(dest/'controls.json',checks)
    for p,h in spec['frozen_sha256'].items():assert hashlib.sha256(Path(p).read_bytes()).hexdigest()==h,p
    print('market parent pool complete',dict(checks),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for n in ('study','source','out'):p.add_argument('--'+n,type=Path,required=True)
    run(**vars(p.parse_args()))
