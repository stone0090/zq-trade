"""Automatic, research-only DL path with preserved earlier independent SF."""
import json
import sys

from 回访保留独立释放 import BASE,FOLLOW,HERE,preserve
from 久离后回访实际门禁 import proof
from 久离后回访 import facts
from 冻结评测 import points

sys.path.insert(0,str(FOLLOW))
from 候选入口 import cold_request as baseline_request
from 同段换层候选 import candidate,proof as layer_proof,runtime


def replay(worker,market):
    published=baseline_request(worker,market)
    first=published['candidate']
    layer=layer_proof(worker,market,first['prediction'])
    prior=candidate(worker,market,first,layer)
    p=prior['prediction']
    if p['grades']['dl']!='S':
        return dict(input_sha=published['input_sha'],original=published['original'],prior=prior,
                    updated=prior,witness=None,sf_evidence=None)
    from v3_entry_events import measure_entry
    at,side,stamp=points(p)
    bars=market['bars'][:at+1]
    end=at-int(measure_entry(bars,side)['proposal_bars'])
    reset=facts(bars,end)
    witness=proof(bars,at,side,reset) if reset else None
    if witness and not witness['protected']:
        edited=candidate(worker,market,prior,witness)
        updated,independent=preserve(worker,market,prior,edited)
    else:
        updated,independent=prior,None
    assert points(updated['prediction'])==(at,side,stamp)
    return dict(input_sha=published['input_sha'],original=published['original'],prior=prior,
                updated=updated,witness=witness,sf_evidence=independent)


def main():
    worker=runtime()
    with worker.deps.threadpool_limits(limits=1):
        for line in sys.stdin:
            if line.strip():
                print(json.dumps(replay(worker,json.loads(line)),ensure_ascii=False,allow_nan=False),flush=True)

if __name__=='__main__':
    main()
