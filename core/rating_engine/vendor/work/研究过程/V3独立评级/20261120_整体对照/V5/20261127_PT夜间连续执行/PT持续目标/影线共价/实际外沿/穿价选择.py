"""Select the outermost actually crossed quote proven by three independent tests."""
from collections import Counter
from pathlib import Path
from statistics import median
import runpy

HERE=Path(__file__).resolve().parent
BEFORE=HERE.parent/'取证.py'
previous=runpy.run_path(str(BEFORE))
scope, guard, windows = (previous[x] for x in ('scope','guard','windows'))


def crossings(rows, start, quote):
    return [i for i,b in enumerate(rows) if i>=start and b['Open']<=quote<b['Close']]


def propose(market,p,reading,model):
    at,side=p['bar'],p['direction']
    a,z=reading['prelaunch']
    entry=windows['Context'].freeze(market,at,side)
    assert windows['digest'](entry.dataset)==p['entry_sha']
    raw=entry.dataset['bars']
    market_side=previous['normalize'](raw,side)
    assert z<reading['launch']<=at
    direction=1 if side=='long' else -1
    unit=median(r['High']-r['Low'] for r in market_side[max(a,z-63):z+1])
    if unit<=0:
        return None
    settled=sorted(r['Close'] for r in market_side[a:z+1])
    frontier=settled[(3*len(settled))//4]
    starts=[a]
    for start,end in windows['candidate_windows'](entry,[a,z]):
        assert start<a and end==z
        phase=windows['facts'](raw,start,a,z)
        if (windows['closed_before_boundary'](phase)
                and windows['compare'](model,{'evidence':phase}) is True):
            starts.append(start)

    best=None
    best_key=None
    for start in sorted(starts,reverse=True):
        candles=market_side[start:z+1]
        reachable={q:path for q in previous['printed_prices'](candles,frontier)
                   if (path:=crossings(market_side,reading['launch'],q))}
        for q,trips,depth,highs in previous['offers'](candles,start,a,unit,reachable):
            if best_key is not None and q<best_key[0]:
                continue
            key=(q,start,trips[-1]['away'],depth)
            if best_key is None or key>best_key:
                price=direction*q
                best=dict(arm='current' if start==a else 'earlier',band=[price,price],
                          span=[start,z], events=trips, weakest_retreat=depth,
                          crossing=reachable[q], extremes=highs)
                best_key=key
    return best


def run():
    ranges=scope.read(windows['PAIR_LOCK'])
    offers, labels, counts={}, {}, Counter()
    for row,p,reading,full in previous['rows']('development'):
        if not reading or p['grades']['pt']!='B' or full:
            continue
        data=row['dataset']
        key='|'.join((data['market'],data['symbol'].upper(),row['cluster']))
        choice=propose(data,p,reading,ranges['groups'][key])
        counts['eligible']+=1
        if choice is None:
            continue
        i=row['id']
        target=next((c['reference'] for c in row['reference']['cells']
                if c['dim']=='pt' and guard['point'](p)==(c['at'],c['side'],c['input_sha'])),None)
        counts['nomination/'+choice['arm']+'/'+str(target)]+=1
        offers[i]=choice
        labels[i]=dict(symbol=data['symbol'],baseline=p['grades']['pt'],target=target)
        print(data['symbol'],target,choice['arm'],choice['span'],choice['band'],flush=True)
    scope.save_once(HERE/'开发实际穿价外沿.json',dict(role='development',scope=scope.sha(scope.ACTIVE),
                   code=scope.sha(Path(__file__)),price_engine=scope.sha(BEFORE),
                   model=scope.sha(windows['PAIR_LOCK']), offers=offers, labels=labels,counts=dict(counts)))
    print(dict(counts),flush=True)


if __name__=='__main__':
    run()
