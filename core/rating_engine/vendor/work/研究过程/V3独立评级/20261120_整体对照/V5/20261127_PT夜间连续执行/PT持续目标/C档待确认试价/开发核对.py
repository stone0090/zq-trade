"""Separate three completed visits and a still-pending third at the frozen clock."""
from collections import Counter
from pathlib import Path
from statistics import median
import runpy

HERE=Path(__file__).resolve().parent
TARGET=HERE.parent
PREV=TARGET/'C档末根新外沿/三轮检验.py'
model=runpy.run_path(str(PREV))
scope,guard=model['scope'],model['guard']
base=model['old']
bridge=runpy.run_path(str(TARGET/'早段端点归属/早窗取证.py'))
BASE=TARGET/'研究库完整增量-terminal-outer.json'


def rows(role):
    p=PREV.parent/(role+'末根整链.json')
    report=scope.read(BASE)
    assert scope.sha(p)==report['proof_files'][role]
    cells=scope.read(p)['changed']
    for row,prior,reading in model['rows'](role):
        i=row['id']
        yield row,cells.get(i,prior),None if i in cells else reading


def evidence(data,p,reading,range_model):
    _,status=base['facts'](data,p,reading)
    if status!='three_confirmed_or_in_progress_on_new_edge':
        return None
    at,side=p['bar'],p['direction']
    a,z=reading['prelaunch']
    launch=reading['launch']
    s=1 if side=='long' else -1
    ctx=base['Context'].freeze(data,at,side)
    assert scope.scope.digest(ctx.dataset)==p['entry_sha']
    native=ctx.dataset['bars']
    folded=base['normalize'](native,side)
    unit=median(b['High']-b['Low'] for b in folded[max(a,z-63):z+1])
    hi=max(s*v for v in reading['band'])
    last_inside=max(i for i in range(a,z+1) if folded[i]['Close']<=hi)
    low=max(b['High'] for b in folded[launch:at+1])
    cap=max(b['High'] for b in folded[last_inside+1:z+1])
    assert hi<low<cap
    marks=[]
    for left,right in sorted({(a,z),*base['candidate_windows'](ctx,[a,z])},reverse=True):
        if right!=z:
            continue
        phase=bridge['facts'](native,left,a,z) if left<a else None
        confirmed=left==a or (bridge['closed_before_boundary'](phase)
                              and bridge['compare'](range_model,{'evidence':phase}) is True)
        if not confirmed:
            continue
        past=folded[left:z+1]
        through=folded[left:at+1]
        for interval in base['probes'](past,low,cap):
            e,wait=base['admitted_visits'](base['measure'](past,interval,unit))
            if len(e)+bool(wait)<3:
                continue
            final,waiting=base['admitted_visits'](base['measure'](through,interval,unit))
            completed=[left+t['peak'] for t in e]
            if len(completed)>=3:
                state='already_three_confirmed'
            else:
                assert wait
                if any(x['first']==wait['first'] for x in final):
                    state='existing_third_later_certified'
                elif waiting and waiting['first']==wait['first']:
                    state='existing_third_remained_pending'
                else:
                    state='existing_third_did_not_survive'
            marks.append(dict(window=[left,z],interval=sorted(s*x for x in interval),
                 completed=completed,from_pending=wait['first']+left if wait else None,
                 outcome=state,now_qualifying=[x['peak']+left for x in final]))
    count=Counter(x['outcome'] for x in marks)
    terminal=folded[-1]
    return dict(ordinal=at,outer=sorted((s*low,s*cap)),old_band=reading['band'],
                entry_price=[s*terminal[x] for x in ('Open','Close')],
                marks=marks,counts=dict(count))


def run():
    policy=bridge['PAIR_LOCK']
    rules=scope.read(policy)
    tally=Counter()
    evidence_rows={}
    for row,p,reading in rows('development'):
        if not reading or p['grades']['pt'] not in ('A','B'):
            continue
        data=row['dataset']
        key='|'.join((data['market'],data['symbol'].upper(),row['cluster']))
        facts=evidence(data,p,reading,rules['groups'][key])
        if not facts:
            continue
        tally.update(facts['counts'])
        ref=next((r['reference'] for r in row['reference']['cells'] if r['dim']=='pt' and
             (r['at'],r['side'],r['input_sha'])==guard['point'](p)),None)
        evidence_rows[row['id']]=dict(symbol=data['symbol'],ref=ref,prior=p['grades']['pt'],evidence=facts)
        print(data['symbol'],ref,facts['counts'],flush=True)
    scope.save_once(HERE/'开发待确认终态.json',dict(role='development',scope=scope.sha(scope.ACTIVE),
        base=scope.sha(BASE),code=scope.sha(Path(__file__)),range_policy=scope.sha(policy),
        cases=evidence_rows,total=dict(tally)))
    print(dict(tally),flush=True)


if __name__=='__main__':
    run()
