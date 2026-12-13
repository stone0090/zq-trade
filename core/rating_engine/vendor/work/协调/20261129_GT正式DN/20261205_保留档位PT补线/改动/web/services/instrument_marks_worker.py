"""Recover drawing coordinates at the saved evaluation point."""
import json
from math import isfinite
from pathlib import Path
import sys
from unittest.mock import patch


def retained_platform(worker, market, prediction):
    """Read the official PT module's observed band when it retains the grade."""
    lk=worker.ty.sf.lk
    pt=lk.pt
    at,side=(prediction[k] for k in ('bar','direction'))
    grades=prediction['grades']
    controls=('bar','direction','entry_sha')
    if grades['dl']!='S' or grades['pt'] not in ('A','B'):
        return None
    with pt.deps.threadpool_limits(limits=1):
        menu=pt.bank.engine.menu(market)
        base=pt.deps.at(pt.bank,market,menu,(at,side),grades['dl'])
        if any(base[k]!=prediction[k] for k in controls):
            return None
        outcome=pt.rate(market,base)
    result=outcome['prediction']
    if (any(result[k]!=prediction[k] for k in controls)
            or any(result['grades'][k]!=grades[k] for k in ('dl','pt'))):
        return None
    if outcome['rule']!='published':
        return lk.display['presentation'](outcome,lk.pt_capture).get('pt_mark')
    reading=lk.pt_capture.get('native')
    if not reading or reading['direction']!=side:
        return None
    left,right=reading['prelaunch']
    low,high=sorted(map(float,reading['band']))
    if (type(left) is int and type(right) is int and type(reading['launch']) is int
            and 0<=left<=right<reading['launch']<=at and all(isfinite(v) for v in (low,high))):
        return [left,right,low,high]
    return None


def recover(snapshot, receipt, *, platform_only=False):
    raise RuntimeError("此研究入口未随评级运行时迁入")


if __name__ == '__main__':
    sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
    data=json.load(sys.stdin)
    print(json.dumps(recover(**data),ensure_ascii=False,allow_nan=False))
