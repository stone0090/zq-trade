"""Run the frozen research PT component on one supplied DL observation.

Input JSON keys: market, at, direction, dl. K indices are zero-based.
The only scores returned are geometric evidence and whether three reactions
were observed on the nominated band. Output receipts contain no grade guess.
"""
from core.rating_engine.paths import REPO_ROOT
import argparse
import json
import math
from pathlib import Path
import sys

REPO = REPO_ROOT

sys.path[:0] = [str(REPO), str(REPO/'scripts/v3_benchmark')]

from scripts.v3_benchmark.modular_v5.contracts import Context, digest
from pt_component import pick

def validate_bar(bar):
    keys=('Open','High','Low','Close','Volume')
    if any(type(bar.get(k)) not in (float,int) or not math.isfinite(bar[k]) for k in keys):
        raise ValueError('OHLCV must be finite numbers')
    if not bar['Low']<=min(bar['Open'],bar['Close'])<=max(bar['Open'],bar['Close'])<=bar['High'] or bar['Volume']<0:
        raise ValueError('Invalid OHLC bounds or volume')
    if not isinstance(bar.get('time'),str) or not bar['time']:
        raise ValueError('Missing candle close time')


def measure(value,include_candidates=False):
    if set(value)!={'market','at','direction','dl'}:
        raise ValueError('Expected market, at, direction and dl')
    market=value['market']
    side=value['direction']
    at=value['at']
    dl=value['dl']
    if set(dl)!={'grade','span'} or dl['grade'] not in ('S','C'):
        raise ValueError('DL must contain a graded S/C and one explicit span')
    span=dl['span']
    if span is not None and (not isinstance(span,list) or len(span)!=2 or
                             any(type(i)!=int for i in span)):
        raise ValueError('Invalid zero-based DL span')
    if type(at)!=int or market['period']!='1h':
        raise ValueError('Expected frozen 1h market and an integer cutoff index')
    ctx=Context.freeze(market,at,side,span)
    bars=ctx.dataset['bars']
    for bar in bars:
        validate_bar(bar)
    if len({bar['time'] for bar in bars})!=len(bars):
        raise ValueError('Duplicate closed-bar time')
    out=dict(input_sha=digest(ctx.dataset), cutoff=bars[-1]['time'], side=side,
             parent=ctx.parent, at=at, algorithm='PT水平选线试验-启动侧外沿')
    if dl['grade']=='C':
        return {**out,'status':'前置否决','line_candidate':None,'evidence':None}
    result,top=pick(ctx)
    if result.status!='measured':
        return {**out,'status':'证据不足','line_candidate':None,'evidence':result.facts}
    selected={k:top[k] for k in ('center','band','accepted','completed_count','last_probe','pending',
                                   'body_cross','recovery','gap_cross','beyond_since','box_edge','current')}
    answer={**out,'status':'当前带三轮已观测' if top['eligible'] else '当前带三轮未证实',
            'line_candidate':top['center'],'gate':top['eligible'],'evidence':selected}
    if include_candidates:
        answer['candidate_pool']=result.facts['shared_nomination']['pool']
    return answer


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--candidates',action='store_true')
    a=p.parse_args()
    print(json.dumps(measure(json.load(sys.stdin),a.candidates),
                     ensure_ascii=False,allow_nan=False,indent=2))


if __name__=='__main__':
    main()

