"""Contrast a one-bar excursion with a persistent full-price separation."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import json

import numpy as np

from 固定点判级拆解 import HERE, PRIOR, BASE, accepted, expected, read, points, supplementary
from 研究行情入口 import runtime


def bars_parts(bars, end):
    prices = np.array([[b[k] for k in ('Open','High','Low','Close')] for b in bars[:end+1]])
    o,h,l,c=prices.T
    unit=float(np.median((h-l)[-90:]))
    return o,h,l,c,unit


def gap_witness(bars,end,central=False):
    q=end-89
    if q<20:
        return None
    o,h,l,c,unit=bars_parts(bars,end)
    if unit<=0.:
        return None
    for sign,top,bottom in ((1,h,l),(-1,-l,-h)):
        x=(o+c)*(.5*sign)
        for i in range(q+1,end-11):
            gap=float(bottom[i]-top[i-1])
            if gap<=0.:
                continue
            old=x[q:i] if central else top[q:i]
            latest=bottom[i:]
            departed=float(np.min(latest)-np.max(old))
            if departed<unit:
                continue
            # The gap remains untraded through the end and the last
            # old bar belongs to a price shelf that includes the 90th bar.
            if float(np.min(latest))<=top[i-1]:
                continue
            if float(np.min(x[i-12:i]))>x[q]+unit:
                continue
            return dict(gap=i,q=q,end=end,prior_edge=sign*float(np.max(old)),
                        first_new=sign*float(np.min(latest)),gap_size=gap,unit=unit,
                        separation=departed,price_basis='body-midpoint' if central else 'OHLC')
    return None


def marginal_witness(bars,end,side,windows=None):
    if windows is not None and (not windows.get('selected_structure') or end-windows['selected_structure'][0]+1<90):
        return None
    q=end-89
    if q<90:
        return None
    from 九十根边界仍是原走势还是已反收 import observe
    raw=observe(bars,side)
    if not raw or not all(raw[k] for k in ('fresh','advance','again','body','retest')):
        return None
    assert raw['start']==q
    o,h,l,c,unit=bars_parts(bars,end)
    if unit<=0.:
        return None
    sign=1 if side=='long' else -1
    lows=(l if sign==1 else -h)
    floor=float(np.min(lows[q-90:q]))
    depth=(floor-sign*c[q])/unit
    reclaimed=bool(np.all(sign*c[q+1:q+4]>floor))
    if depth>.25 or not reclaimed:
        return None
    # The bar just before the tiny excursion must have tested the same
    # boundary. Three finished closes reclaim it. Later swings within
    # the active parent are immaterial to this single-reset observation.
    if lows[q-1]-floor>.25*unit or abs(lows[q]-lows[q-1])>.25*unit:
        return None
    if abs(c[q]-o[q])>=abs(c[q-1]-o[q-1]):
        return None
    return dict(q=q,floor=sign*floor,close=float(c[q]),unit=unit,depth=float(depth),
                next_close=float(c[q+1]),last=float(c[end]))


def from_development():
    rows,results=accepted('development')
    for row in rows:
        k=row['id']
        p=results[k]['prediction']
        truth=expected(next(c for c in row['reference']['cells'] if c['dim']=='dl'))
        t,s,sha=points(p)
        obs=read(BASE/'development-实际结构'/f'{k}.json')
        for arm in ('auto','fixed'):
            if obs[arm]['entry_sha']==sha:
                w=obs[arm]
                break
        else:
            raise RuntimeError('Training point changed; compute original right edge')
        yield dict(id=k,role='development',chart=row['dataset'],entry=(t,s,sha),
                   prior=p['grades']['dl'],truth=truth[3] if truth[:3]==(t,s,sha) else None,
                   e=w['end'],spans=w['spans'])


def from_supplementary():
    charts={r['id']:r for r in supplementary()}
    for m in read(PRIOR/'实际判级对照.json')['rows']:
        assert m['aligned']
        r=charts[m['id']]
        windows={k:(v['left'],v['right']) for k,v in m['windows'].items()}
        yield dict(id=m['id'],role='supplementary',chart=r['dataset'],entry=m['entry'],
                   prior=m['verdict'],truth=m['truth'],e=r['e'],spans=windows)


def check(r):
    runtime()
    at,side,_=r['entry']
    b=r['chart']['bars'][:at+1]
    end=r['e']
    if r['prior']=='S':
        options={'full_price_gap':gap_witness(b,end),
                 'paid_center_gap':gap_witness(b,end,True)}
    elif r['prior']=='C':
        options={'marginal_legacy':marginal_witness(b,end,side,r['spans'])}
    else:
        return None
    if not any(options.values()):
        return None
    return {k:r[k] for k in ('id','role','entry','prior','truth')} | dict(
        symbol=r['chart']['symbol'],options={k:v for k,v in options.items() if v is not None},
    )


def main():
    rows=[*from_development(),*from_supplementary()]
    with ProcessPoolExecutor(6) as pool:
        moves=[q for q in pool.map(check,rows,chunksize=4) if q]
    n=Counter()
    for r in moves:
        for mode in r['options']:
            kind='unscored' if r['truth'] is None else 'loss' if r['truth']==r['prior'] else 'gain'
            n[r['role']+'/'+mode+'/'+kind]+=1
    with (HERE/'价区隔离单因素.json').open('x') as f:
        json.dump(dict(counts=dict(n),moves=moves,n=len(rows)),f,ensure_ascii=False,allow_nan=False,indent=2)
    print(dict(n),[(r['symbol'],r['role'],r['prior'],list(r['options'])) for r in moves],flush=True)


if __name__=='__main__':
    main()
