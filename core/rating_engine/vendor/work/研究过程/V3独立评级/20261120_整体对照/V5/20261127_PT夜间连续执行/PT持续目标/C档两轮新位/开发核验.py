"""Check how many independent contacts actually reached a newer, not-yet-reached edge."""
from collections import Counter
from pathlib import Path
from statistics import median
import runpy

HERE=Path(__file__).resolve().parent
TARGET=HERE.parent
PREV=TARGET/'C档待确认试价/开发核对.py'
previous=runpy.run_path(str(PREV))
scope,guard,base=(previous[k] for k in ('scope','guard','base'))
missing=runpy.run_path(str(TARGET/'缺观察窗补证/候选窗检查.py'))
native_read=TARGET.parent/'PT分档230/行情事实'
BASE=TARGET/'研究库完整增量-pending-outer.json'


def rows(role):
    delta=PREV.parent/(role+'待确认整链.json')
    assert scope.sha(delta)==scope.read(BASE)['proof_files'][role]
    changes=scope.read(delta)['changed']
    for row,p,reading in previous['rows'](role):
        i=row['id']
        yield row,changes.get(i,p),None if i in changes else reading


def scan_history(market,p,reading):
    at,side=p['bar'],p['direction']
    context=base['Context'].freeze(market,at,side)
    assert scope.scope.digest(context.dataset)==p['entry_sha']
    direction=1 if side=='long' else -1
    bars=base['normalize'](context.dataset['bars'],side)
    if reading:
        a,z=reading['prelaunch']
        launch=reading['launch']
        unit=median(x['High']-x['Low'] for x in bars[max(a,z-63):z+1])
        if unit<=0:
            return None,'unmeasurable_price_scale'
        box=sorted(direction*x for x in reading['band'])
        confirmed,pending=base['admitted_visits'](base['measure'](bars[a:z+1],box,unit))
        if len(confirmed)<3:
            return None,'less_than_three_on_original_band'
        peaks=[a+x['peak'] for x in confirmed[-3:]]
        spans=base['candidate_windows'](context,[a,z])
        starts=sorted({a}|{x for x,end in spans if end==z},reverse=True)
    else:
        recovered=missing['compute'](market,p)
        if not recovered or len(recovered['families'])!=1:
            return None,'missing_or_disputed_market_structure'
        member=recovered['families'][0]
        if len(member['observations'])<2 or len({o['price'] for o in member['observations']})!=1:
            return None,'independent_missing_window_lacked_consensus'
        launch=recovered['launch']
        z=launch-1
        starts=sorted({q['window'][0] for q in member['observations']},reverse=True)
        a=starts[0]
        assert all(w['window'][1]==z for w in member['observations'])
        unit=median(x['High']-x['Low'] for x in bars[max(a,z-63):z+1])
        if unit<=0:
            return None,'unmeasurable_price_scale'
        peaks=member['peaks']

    from_market=[bars[i]['High'] for i in peaks]
    lo,hi=sorted(from_market[-2:])
    eps=max(unit*1e-8,1e-12)
    if from_market[0]>=lo-eps:
        return None,'earlier_reaction_reached_new_quotes'
    terminal=bars[launch:at+1]
    if any(t['High']>=lo-eps for t in terminal):
        return None,'fixed_launch_has_reached_new_quotes_or_is_already_past_them'
    best_count=0
    strongest=None
    for first in starts:
        window=bars[first:z+1]
        for quote in base['probes'](window,lo,hi):
            confirmed,pending=base['admitted_visits'](base['measure'](window,quote,unit))
            count=len(confirmed)+bool(pending)
            if count>=3:
                return None,'same_outer_range_can_show_three'
            if count>best_count:
                best_count=count
                strongest=dict(window=[first,z],band=sorted(direction*q for q in quote),
                  confirmed=[first+x['peak'] for x in confirmed], pending=first+pending['first'] if pending else None)
    if best_count!=2:
        return None,'second_historical_trial_not_confirmed_or_visible'
    return dict(old_three_peaks=peaks,peak_quotes=[direction*x for x in from_market],
          newer_range=sorted(direction*x for x in (lo,hi)),native_missing=reading is None,
          best=strongest,terminal=[launch,at],starts=starts),'two_later_tests_on_new_outer'


def run():
    tally=Counter()
    cases={}
    for row,p,reading in rows('development'):
        i,m=row['id'],row['dataset']
        if p['grades']['dl']!='S' or p['grades']['pt'] not in ('A','B'):
            continue
        if not reading:
            r=scope.read(native_read/'development'/(i+'.json'))
            if r['prediction']!=p or r['reading'] is not None:
                continue
            assert r['input_sha']==scope.scope.digest(m)
        f,reason=scan_history(m,p,reading)
        label=next((c['reference'] for c in row['reference']['cells'] if c['dim']=='pt' and
                    (c['at'],c['side'],c['input_sha'])==guard['point'](p)),None)
        tally[reason]+=1
        tally[reason+'/'+str(label)]+=1
        if f:
            cases[i]=dict(symbol=m['symbol'],ref=label,prior=p['grades']['pt'],proof=f)
        if f or label=='C':
            print(m['symbol'],label,reason,f,flush=True)
    scope.save_once(HERE/'开发两轮新位.json',dict(role='development',scope=scope.sha(scope.ACTIVE),
        code=scope.sha(Path(__file__)),base=scope.sha(BASE),cases=cases,counts=dict(tally)))
    print(dict(tally),flush=True)


if __name__=='__main__':
    run()
