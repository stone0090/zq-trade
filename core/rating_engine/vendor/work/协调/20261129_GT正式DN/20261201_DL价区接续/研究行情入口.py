"""Reproduce the protected 185/188, 46/55 candidate from frozen market inputs."""
import json
import sys

from 本轮基线 import LAST

from 候选行情入口 import replay as previous_replay,runtime
from 同段首破收线 import apply,observe


def replay(worker,market):
    previous=previous_replay(worker,market)
    base=previous['updated']
    witness=observe(market,base)
    updated=apply(worker,market,base,witness) if witness else None
    return dict(input_sha=previous['input_sha'],original=previous['original'],prior=base,
                updated=(updated if updated is not None else base),continuation=witness if updated else None)


if __name__=='__main__':
    worker=runtime()
    with worker.deps.threadpool_limits(limits=1):
        for line in sys.stdin:
            if line.strip():
                print(json.dumps(replay(worker,json.loads(line)),ensure_ascii=False,allow_nan=False),flush=True)
