"""Check whether both completed breaks invalidate the original parent price shelf."""
from collections import Counter
import json

import numpy as np

from 段落事件账本 import HERE, market_cases, runs
from 价格复现的起点排序 import read


def witness(bars,end,direction,*,failed_bounce=False):
    q=end-89
    if q<25:
        return {}
    o,h,l,c=np.asarray([[r[k] for k in ('Open','High','Low','Close')]
                        for r in bars[:end+1]]).T
    s=1 if direction=='long' else -1
    wick=s*(l if s==1 else h)
    close=s*c
    paid=s*(o+c)/2
    unit=float(np.median((h-l)[q:]))
    if unit<=0:
        return {}
    before=slice(q-20,q+9)
    core=float(np.median(paid[before]))
    outer=float(np.min(wick[before]))
    inner=float(np.quantile(paid[before],.15))
    out={}
    for kind,floor in (('outer_wick',outer),('paid_body',inner)):
        if failed_bounce:
            # A break can spend the next finished bar on the rail. Open and
            # close may straddle it even though the excursion has begun.
            outside=wick<=floor
            continuation=np.r_[outside[1:],False]
            below=outside&(continuation|np.r_[False,outside[:-1]])
        else:
            below=(close<=floor)&(paid<=floor)
        inspect=[(a,b) for a,b in runs(below) if q+10<=a<=end-22 and b-a>=2]
        for a,b in inspect:
            if failed_bounce and min(close[a:b])>floor:
                continue
            first=float(np.min(wick[a:b]))
            # A real recovery attempt between the two breaches. It is
            # absorbed below the old traded center before a new lower low.
            for lower in range(b+6,min(a+38,end-6)):
                if wick[lower]>=first-unit or close[lower]>=first-unit/2:
                    continue
                between=close[b:lower]
                rescue=float(np.max(between))
                recovery_level=first+unit if failed_bounce else floor
                if rescue<recovery_level or rescue>=core:
                    continue
                if int(np.argmax(between))+b>=lower-2:
                    continue
                if np.max(close[a:lower+1])>=core:
                    continue
                # The most recent move returns through the former price.
                # This clause only admits price-overlap examples.
                if not np.any((paid[lower+1:]>=core)&(close[lower+1:]>=core)):
                    continue
                out[kind]=dict(q=q,first_departure=int(a),return_try=float(rescue),
                               lower_break=lower,first_low=first,floor=floor,old_core=core,unit=unit)
                break
            if kind in out:
                break
    return out


def sources():
    yield from market_cases()
    refs={r['symbol']:r for r in read(HERE/'同价异序原行情冷算.json')['cases']}
    for chart in read(HERE/'同价异序裸图输入.json'):
        r=refs[chart['symbol']]
        final=r['runs'][-1]
        if not final['aligned'] or r['manual'] is None:
            continue
        yield dict(id=chart['prefix']['sha256'],role='price-pair',chart=chart['full'],
                   truth=r['manual'],prior=final['grade'],e=chart['end'],entry=tuple(r['target']))


def main():
    stats=Counter()
    rows=[]
    for r in sources():
        role=r['role']
        stats[role+'/n']+=1
        if r['prior']!='S':
            continue
        physics=(r['chart']['bars'],r['e'],r['entry'][1])
        evidence=witness(*physics)
        evidence.update({k+'_failed_bounce':v for k,v in witness(*physics,failed_bounce=True).items()})
        if not evidence:
            continue
        flag='gain' if r['truth']=='C' else 'loss' if r['truth']=='S' else 'unscored'
        for k in evidence:
            stats[f'{role}/{k}/{flag}']+=1
        rows.append({k:r[k] for k in ('id','role','truth','prior')}|
                    dict(symbol=r['chart']['symbol'],evidence=evidence))
    report=dict(counts=dict(stats),rows=rows)
    contents=json.dumps(report,ensure_ascii=False,indent=2,allow_nan=False)
    with (HERE/'连续两次远端破位补充预检.json').open('x') as f:
        f.write(contents+'\n')
    print(dict(stats))
    print([(r['symbol'],r['truth'],list(r['evidence'])) for r in rows])


if __name__=='__main__':
    main()
