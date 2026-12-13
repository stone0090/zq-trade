"""Look for positive evidence that an old PT line no longer counts toward the current obstacle."""
from collections import Counter
from pathlib import Path
from statistics import median
import runpy

HERE=Path(__file__).resolve().parent
NIGHT=HERE.parents[1]
EDGE=HERE.parent/'价带双边界/摆动独立提名.py'
edge=runpy.run_path(str(EDGE))
scope=edge['scope']
baseline=runpy.run_path(str(HERE.parent/'早段端点归属/实际门禁.py'))
guard=baseline['judge']
from pt_check import Context
from pt_window_handoff import candidate_windows


def admitted_visits(episode):
    phase=episode['final_era']
    events=[e for e in episode['standard'] if e['era']==phase]
    pending=episode['pending']
    if not pending or pending['era']!=phase or not pending.get('arrives_inside') or pending['rejected']:
        pending=None
    return events,pending


def evidence(market,pred,read,styles=('settled_old_level','outer_without_recovered_tests')):
    at,side=pred['bar'],pred['direction']
    sign=1 if side=='long' else -1
    a,z=read['prelaunch']
    assert a<z<at
    prefix=Context.freeze(market,at,side)
    assert scope.scope.digest(prefix.dataset)==pred['entry_sha']
    unit=median(k['High']-k['Low'] for k in market['bars'][max(a,z-63):z+1])
    if unit<=0:
        return dict(reason='missing_quote_scale')
    series=edge['normalize'](prefix.dataset['bars'],side)
    shell=series[a:z+1]
    old=sorted(sign*x for x in read['band'])
    result=edge['measure'](shell,old,unit)
    current,_=admitted_visits(result)
    releases=result['releases']
    if not releases or current or shell[-1]['Close']<=old[1]:
        return dict(reason='old_edge_not_confirmed_obsolete')
    later=releases[-1]['confirmed']+1
    # Measure the new regime from where its survival was observable, and
    # compare all candidate starts before deciding a lack of evidence is a veto.
    if len(shell)-later<7:
        return dict(reason='replacement_phase_too_short')
    attempt=series[z+1:at+1]
    reached=max(x['High'] for x in attempt)
    high=max(r['High'] for r in shell[later:])
    # An outlying prior quote that today's action did not test stays out.
    if reached<high:
        return dict(reason='terminal_action_did_not_reach_new_edge')
    target=(max(old[1],high-unit),high)
    if target[0]>=target[1]:
        return dict(reason='no_separate_outer_edge')
    later_events,pending=admitted_visits(edge['measure'](shell[later:],target,unit))
    named=len(later_events)+bool(pending)
    if named!=2:
        return dict(reason='replacement_does_not_show_exactly_two_trials',count=named)
    starts=sorted({a,*[x for x,end in candidate_windows(prefix,[a,z]) if end==z]})
    rivals=[]
    for x in starts:
        height=series[x:z+1]
        for quote in (old,target):
            complete,waiting=admitted_visits(edge['measure'](height,quote,unit))
            if len(complete)>=3:
                rivals.append([x,z,list(quote),len(complete)])
    return dict(reason='two_trials_with_obsolete_old_level', proposed=list(reversed([-v for v in target]))
                if sign<0 else list(target),previous=read['band'],old_level_reset=a+later-1,
                trials=named,rivals=rivals, flags={styles[0]:True,styles[1]:not rivals})


def run():
    rows=scope.load_split('development')
    previous=baseline['incumbent_overrides']('development')
    report={}
    counts=Counter()
    for r in rows:
        ident=r['id']
        native=scope.read(NIGHT/'PT分档230/行情事实/development'/(ident+'.json'))
        p=native['prediction']
        old=previous.get(ident,p)
        read=native['reading']
        if old!=p or p['grades']['dl']!='S' or p['grades']['pt'] not in ('A','B') or not read:
            continue
        assert native['input_sha']==scope.scope.digest(r['dataset'])
        offer=evidence(r['dataset'],p,read)
        counts[offer['reason']]+=1
        if not offer.get('flags'):
            continue
        pt=next((x for x in r['reference']['cells'] if x['dim']=='pt'),None)
        exact=(pt is not None and guard['point'](p)==(pt['at'],pt['side'],pt['input_sha']) and
                 guard['record'](r['reference'],p)['prefix']['dl'])
        target=pt['reference'] if exact else None
        for mode,approved in offer['flags'].items():
            if approved:
                counts[f'{mode}/{target}']+=1
                counts[f'{mode}/regression']+=p['grades']['pt']==target
        report[ident]=dict(market=offer,target=target,incumbent=p['grades']['pt'])
    counts=dict(counts)
    scope.save_once(HERE/'开发旧位实测.json',dict(role='development',scope=scope.sha(scope.ACTIVE),
        code=scope.sha(Path(__file__)), counts=counts, candidates=report,production_untouched=True))
    print(counts,flush=True)


if __name__=='__main__':
    run()
