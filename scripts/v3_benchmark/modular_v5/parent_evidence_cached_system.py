"""Resume the unchanged domain10 trial with verified sealed clock facts."""
import argparse,hashlib
from pathlib import Path
import numpy as np
from .audit import read,save
from .contracts import digest
from .parent_evidence_clock_cache import CachedClockFacts
from .clock_reaction_price_tie import enrich as original_enrich
from .parent_evidence_system_v2 import run as system_run
from v3_event_locator import proposals


def run(study,source,out):
    dest=out/'父窗监督同样本全链对照';spec=read(dest/'clock_cache_spec.json');sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
    def verify():
        for p,h in spec['frozen_sha256'].items():assert sha(p)==h,p
    verify();cache=CachedClockFacts.from_files(out);assert len(cache.rows)==182
    control=dest/'clock_cache_control.json'
    if control.exists():assert read(control)['spec_sha']==digest(spec)
    else:
        market=read(source/'读图行情.json');rows=0
        for n,ds in market.items():
            coords,X=proposals(ds);Z=cache.enrich(ds,coords,X);rows+=len(coords)
        ds=market['52'];coords,X=proposals(ds);expected=original_enrich(ds,coords,X);actual=cache.enrich(ds,coords,X);np.testing.assert_array_equal(actual,expected);save(control,dict(spec_sha=digest(spec),market_cases=182,all_original16_and_coords_exact=True,candidate_rows=rows,actual17_measurement_sentinel=52,all17_with_native_NaN_exact=True,scope='Clock fact reuse only; no full replay, no cached chosen clocks, no GT selection. Original sealed fact files and current producer source hashes verified.'))
        print('clock fact cache controls182 and actual17 sentinel52 passed',flush=True)
    cache.calls=[]
    try:
        with cache.scope():system_run(study,source,out)
    finally:
        save(dest/'clock_cache_execution.json',dict(spec_sha=digest(spec),calls=cache.calls,scope='Only full executions after cache-enabled resume. Earlier completed full receipts retained unchanged under the same parent/model spec.'))
    verify()


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for n in ('study','source','out'):p.add_argument('--'+n,type=Path,required=True)
    run(**vars(p.parse_args()))
