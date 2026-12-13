"""Measure actual within-band trade and rejection intersections for the last three retests."""
from collections import Counter
from itertools import product
from pathlib import Path
from statistics import median
import runpy

HERE=Path(__file__).resolve().parent
TARGET=HERE.parent
PREV=TARGET/'第三轮越价再退/开发取证.py'
stage=runpy.run_path(str(PREV))
scope,guard=(stage[k] for k in ('scope','guard'))
normalize, measure, current=(stage[k] for k in ('normalize','measure','current'))
BASE=TARGET/'研究库完整增量-third-gap.json'


def intersections(a,b):
    return sorted({(max(lo0,lo1),min(hi0,hi1)) for (lo0,hi0),(lo1,hi1) in product(a,b)
                if max(lo0,lo1)<=min(hi0,hi1)})


def relation(candles, trials, band, units):
    eps=max(units*1e-8,1e-12)
    paths=[]
    for case in trials:
        reaches=[]
        wicks=[]
        for index in case['contacts']:
            b=candles[index]
            lo,hi=max(b['Low'],band[0]),min(b['High'],band[1])
            if lo<=hi:
                reaches.append((lo,hi))
                wick=max(lo,b['Open'],b['Close'])
                if wick<=hi:
                    wicks.append((wick,hi))
        assert reaches
        q=candles[case['away']]
        peak=candles[case['peak']]
        paths.append(dict(trades=reaches,wick_rejections=wicks,
            peak=case['peak'],contacts=list(case['contacts']),away=case['away'],
            peak_high=peak['High'],body_ceiling=max(peak['Open'],peak['Close']),
            departure=(min(peak['High'],band[1])-q['Close'])/units))
    early=intersections(*(p['wick_rejections'] for p in paths[:2]))
    established=intersections(*(p['trades'] for p in paths[:2]))
    final_wick=intersections(early,paths[-1]['wick_rejections'])
    final_trades=intersections(established,paths[-1]['trades'])
    late_trade_high=max(q[1] for q in paths[-1]['trades'])
    early_low=min((q[0] for q in early),default=band[0])
    # The outer line actually printed on both previous tests is bounded by
    # the lower of the two earlier highs, separate from the whole rejection range.
    old_limit=min(p['peak_high'] for p in paths[:2])
    distal=early and late_trade_high<early_low-eps
    guarded=not final_wick and bool(early)
    latest_below_peak=min(trials[-1]['contacts'],default=0) >= 1 and paths[-1]['peak_high']<old_limit-eps
    formed_early=max(q[1] for q in early)-early_low if early else None
    features=[(old_limit-paths[-1]['peak_high'])/units,bool(early),bool(final_wick),
              bool(final_trades),0 if formed_early is None else formed_early/units,
              min(x['departure'] for x in paths),paths[-1]['departure'],
              (early_low-late_trade_high)/units]
    return dict(earlier=early, last_reaches_both=bool(final_trades), last_rejects_both=bool(final_wick),
                last_is_wholly_inside_earlier=bool(distal), earlier_agreement_no_final_rejection=guarded,
                last_below_two_peaks=latest_below_peak, features=features, quotes=paths)


def evidence(data,p,reading):
    a,z=reading['prelaunch']
    assert z<reading['launch']<=p['bar']
    s=1 if p['direction']=='long' else -1
    candles=normalize(data['bars'][a:z+1],p['direction'])
    unit=median(q['High']-q['Low'] for q in candles[-64:])
    if unit<=0:
        return None
    band=sorted(s*x for x in reading['band'])
    trials=current(measure(candles,band,unit))
    if len(trials)<3:
        return None
    recent=relation(candles,trials[-3:],band,unit)
    recent.update(window=[a,z], direction=p['direction'],band=reading['band'],unit=unit)
    return recent


def rows(role):
    checkpoint=scope.read(BASE)
    fact=TARGET/'第三轮越价再退'/(role+'未回整链.json')
    assert scope.sha(fact)==checkpoint['proof_files'][role]
    delta=scope.read(fact)['changed']
    for row,p,r in stage['stage']['rows'](role):
        i=row['id']
        yield row,delta.get(i,p),None if i in delta else r


def run():
    counts=Counter()
    facts={}
    for row,p,reading in rows('development'):
        if not reading or p['grades']['pt'] not in ('A','B'):
            continue
        values=evidence(row['dataset'],p,reading)
        if values is None:
            continue
        ref=next((c['reference'] for c in row['reference']['cells'] if c['dim']=='pt'
                  and (c['at'],c['side'],c['input_sha'])==guard['point'](p)),None)
        pt=p['grades']['pt']
        counts['cohort/'+pt+'/'+str(ref)]+=1
        for marker in ('last_is_wholly_inside_earlier','earlier_agreement_no_final_rejection','last_below_two_peaks'):
            if values[marker]:
                counts[marker+'/'+pt+'/'+str(ref)]+=1
        facts[row['id']]=dict(symbol=row['dataset']['symbol'],incumbent=pt,target=ref,evidence=values)
        if pt=='A' and (ref=='B' or values['last_is_wholly_inside_earlier']):
            print(row['dataset']['symbol'],pt,ref,
                  [k for k in values if k.startswith(('last_is','earlier_agreement','last_below')) and values[k]],
                  [round(x,4) for x in values['features']],flush=True)
    scope.save_once(HERE/'开发触及对照.json',dict(role='development',scope=scope.sha(scope.ACTIVE),
        base=scope.sha(BASE),source=scope.sha(Path(__file__)),facts=facts,counts=dict(counts)))
    print(dict(sorted(counts.items())),flush=True)


if __name__=='__main__':
    run()
