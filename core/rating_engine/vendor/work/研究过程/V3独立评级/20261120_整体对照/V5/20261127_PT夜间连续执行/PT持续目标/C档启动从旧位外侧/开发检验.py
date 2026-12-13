"""Test whether a fixed PT score is attached to an edge already behind the active move."""
from collections import Counter
from itertools import product
from pathlib import Path
from statistics import median
import runpy

HERE=Path(__file__).resolve().parent
TARGET=HERE.parent
PREV=TARGET/'带内旧位真实穿越/开发对照.py'
old=runpy.run_path(str(PREV))
scope,guard=(old[k] for k in ('scope','guard'))
normalize,measure=(old[k] for k in ('normalize','measure'))
BASE=TARGET/'研究库完整增量-old-outer.json'
protocol=runpy.run_path(str(TARGET/'C档已越旧位/开发对照.py'))
Context,candidate_windows,admitted_visits=(protocol[k] for k in ('Context','candidate_windows','admitted_visits'))


def rows(role):
    f=TARGET/'带内旧位真实穿越'/(role+'旧位整链.json')
    assert scope.sha(f)==scope.read(BASE)['proof_files'][role]
    changes=scope.read(f)['changed']
    for row,p,reading in old['rows'](role):
        i=row['id']
        yield row,changes.get(i,p),None if i in changes else reading


def probes(bars, lo,hi):
    supplies={lo,hi}|{v for b in bars for v in (b['High'],b['Low'],b['Close'],b['Open']) if lo<v<hi}
    return sorted((a,b) for a,b in product(supplies,supplies) if a<=b)


def facts(data,p,reading):
    at,side=p['bar'],p['direction']
    a,z=reading['prelaunch']
    assert z<reading['launch']<=at
    ctx=Context.freeze(data,at,side)
    assert scope.scope.digest(ctx.dataset)==p['entry_sha']
    s=1 if side=='long' else -1
    lo,hi=sorted(s*x for x in reading['band'])
    series=normalize(ctx.dataset['bars'],side)
    unit=median(q['High']-q['Low'] for q in series[max(a,z-63):z+1])
    if unit<=0:
        return None,'no_nonzero_activity'
    eps=max(unit*1e-8,1e-12)
    launch=series[reading['launch']:at+1]
    if launch[0]['Open']<=hi+eps:
        return None,'fixed_launch_first_opens_inside_or_at_old_edge'
    if launch[-1]['Close']>=launch[0]['Open']-eps:
        return None,'fixed_launch_keeps_moving_outward'
    if series[z]['Close']<=hi+eps:
        return None,'last_prelaunch_not_beyond_old'
    opened=next((i for i in range(z,a-1,-1) if series[i]['Close']<=hi+eps),None)
    if opened is None:
        return None,'no_observed_old_inside_state'
    moved=next((i for i in range(opened+1,z+1)
                if series[i]['Open']<=hi+eps and series[i]['Close']>hi+eps),None)
    if moved is None:
        return None,'gap_over_old_edge_without_actual_crossing'
    extension=max(q['High'] for q in series[moved:z+1])
    lowest=max(q['High'] for q in launch)
    if lowest>=extension-eps:
        return None,'active_entry_equals_or_extends_latest_extreme'
    if lowest<=hi+eps:
        return None,'old_and_active_price_envelopes_not_separated_by_trade'
    pool=candidate_windows(ctx,[a,z])
    starts=sorted({a,*[i for i,end in pool if end==z]},reverse=True)
    best=None
    for start in starts:
        bars=series[start:z+1]
        for bounds in probes(bars,lowest,extension):
            confirmed,pending=admitted_visits(measure(bars,bounds,unit))
            count=len(confirmed)+bool(pending)
            if count>=3:
                return None,'three_confirmed_or_in_progress_on_new_edge'
            if not best or count>best['count']:
                best=dict(w=[start,z], band=sorted(s*x for x in bounds),count=count,
                    observed=[i['peak']+start for i in confirmed],
                    pending=pending['first']+start if pending else None)
    if not best or best['count']!=2:
        return None,'no_evidence_of_exactly_two'
    return dict(moved=moved,old_band=reading['band'],outer=sorted((s*lowest,s*extension)),
                best=best,starts=starts,release_open=s*launch[0]['Open'],
                release_close=s*launch[-1]['Close']), 'two_on_new_outer_after_old_was_crossed'


def run():
    counts=Counter()
    cases={}
    for row,p,r in rows('development'):
        if not r or p['grades']['pt'] not in ('A','B'):
            continue
        q,reason=facts(row['dataset'],p,r)
        ref=next((v['reference'] for v in row['reference']['cells'] if v['dim']=='pt'
                    and guard['point'](p)==(v['at'],v['side'],v['input_sha'])),None)
        counts[reason]+=1
        counts['reason/'+reason+'/'+str(ref)]+=1
        if q or ref=='C':
            print(row['dataset']['symbol'],p['grades']['pt'],ref,reason,q if q else '',flush=True)
        if q:
            cases[row['id']]=dict(symbol=row['dataset']['symbol'],incumbent=p['grades']['pt'],
                                 reference=ref,proof=q)
    scope.save_once(HERE/'开发新旧外沿.json',dict(scope=scope.sha(scope.ACTIVE),role='development',
        source=scope.sha(Path(__file__)),base=scope.sha(BASE),counts=dict(counts),cases=cases))
    print(dict(counts),flush=True)


if __name__=='__main__':
    run()
