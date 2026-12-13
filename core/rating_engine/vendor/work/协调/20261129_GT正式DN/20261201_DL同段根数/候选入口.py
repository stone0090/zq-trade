from contextlib import nullcontext
from pathlib import Path
import json
import sys

from 冻结评测 import points
from 整理否决 import apply
from 训练取证 import inspect, runtime


def qualify(market, original, worker, observed=None):
    prediction=original['prediction']
    if prediction['grades']['dl']!='S':
        return original, None
    at,side,prefix=points(prediction)
    observed=inspect(market,at,side,worker) if observed is None else observed
    assert prefix==observed['entry_sha']
    evidence=dict(end=observed['end'],visits=observed['visits'],
                  rooted=bool(observed['maturity']) or observed['head']['long'])
    reason=apply(market,prediction,observed['spans'],evidence)
    if not reason:
        return original,None
    regraded=worker.deps.at(worker.ty.bank,market,worker.ty.engine.menu(market),(at,side),'C')
    assert points(regraded)==(at,side,prefix)
    assert regraded['grades']['dl']=='C'
    assert all(v=='不适用' for k,v in regraded['grades'].items() if k!='dl')
    loc={k:prediction[k] for k in ('bar','direction','entry_sha')}
    changed={**original,'prediction':regraded,'sf_observation':dict(loc,sf='不适用'),
             'ty_observation':dict(loc,ty='不适用',span=None,launch=None),'ty_reason':None,'dn_reason':None,
             'basis':{'changed_dimensions':['dl'],'dl_reason':reason}}
    return changed, reason


def cold_request(worker, market):
    original = worker.rate(market)
    candidate, reason = qualify(market,original,worker)
    return {'input_sha':worker.deps.digest(market),'original':original,'candidate':candidate,'reason':reason}


def main():
    worker=runtime()
    with worker.deps.threadpool_limits(limits=1):
        for line in sys.stdin:
            market=json.loads(line)
            print(json.dumps(cold_request(worker,market),ensure_ascii=False,allow_nan=False),flush=True)


if __name__=='__main__':
    main()
