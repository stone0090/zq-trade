"""Measure whether each same-level retest actually returns through the consolidation core."""
from collections import Counter
from itertools import combinations
from pathlib import Path
from statistics import median
import runpy

HERE=Path(__file__).resolve().parent
TARGET=HERE.parents[1]
PREV=TARGET/'C档两轮新位/开发核验.py'
previous=runpy.run_path(str(PREV))
scope,guard,base=(previous[k] for k in ('scope','guard','base'))
normalize,measure=(base[k] for k in ('normalize','measure'))
BASE=TARGET/'研究库完整增量-two-outer.json'


def rows(role):
    right=PREV.parent/(role+'两轮整链.json')
    assert scope.sha(right)==scope.read(BASE)['proof_files'][role]
    delta=scope.read(right)['changed']
    for row,p,r in previous['rows'](role):
        i=row['id']
        yield row,delta.get(i,p),None if i in delta else r


def study(data,p,reading):
    a,z=reading['prelaunch']
    launch=reading['launch']
    assert a<=z<launch<=p['bar']
    sign=1 if p['direction']=='long' else -1
    lo,hi=sorted(sign*x for x in reading['band'])
    signed=normalize(data['bars'][a:p['bar']+1],p['direction'])
    candles=signed[:z-a+1]
    unit=median(t['High']-t['Low'] for t in candles[-64:])
    if unit<=0:
        return None
    central=median((b['Open']+b['Close'])/2 for b in candles)
    opts=sorted({lo,hi}|{b['High'] for b in candles if lo<b['High']<hi})
    receipts=[]
    native=measure(candles,(lo,hi),unit)
    standard=[event for event in native['standard'] if event['era']==native['final_era']]
    anchor={i for ev in standard for i in ev['contacts']}
    for q in opts:
        if q<=central:
            continue
        single=measure(candles,(q,q),unit)
        support=[x for x in single['standard'] if x['era']==single['final_era']
                 and anchor.intersection(x['contacts'])]
        for xs in combinations(support,3):
            days=[data['bars'][a+x['peak']]['time'][:10] for x in xs]
            if len(set(days))!=3:
                continue
            if any(b['Close']>q for b in candles[xs[0]['first']:]):
                continue
            highs=[candles[x['peak']]['High'] for x in xs]
            exact=all(v==q for v in highs)
            ends=[xs[1]['first'],xs[2]['first'],len(candles)]
            swings=[candles[e['away']:stop] for e,stop in zip(xs,ends,strict=True)]
            assert all(swings)
            beyond=[min(max(b['Open'],b['Close']) for b in s) for s in swings]
            settled=[min(b['Close'] for b in s) for s in swings]
            cross=[a+i for i,b in enumerate(signed) if a+i>=launch and b['Open']<=q<b['Close']]
            receipt=dict(quote=sign*q,center=sign*central,points=[a+e['peak'] for e in xs],
                peak_prices=[sign*h for h in highs],exact=exact,
                full_bodies_beyond_core=[v<=central for v in beyond],close_beyond_core=[v<=central for v in settled],
                distance_units=[(q-v)/unit for v in settled],strengths=[(q-v)/unit for v in beyond],
                cross=cross,terminal_holds=signed[-1]['Close']>q)
            receipts.append(receipt)
    return receipts


def run():
    tally=Counter()
    cases={}
    for row,p,r in rows('development'):
        if not r or p['grades']['pt']!='A':
            continue
        m=row['dataset']
        truths=[v['reference'] for v in row['reference']['cells'] if v['dim']=='pt'
                and (v['at'],v['side'],v['input_sha'])==guard['point'](p)]
        target=truths[0] if truths else None
        facts=study(m,p,r)
        if facts is None:
            continue
        tally['eligible/'+str(target)]+=1
        groups={
          'three_on_same_actual_quote':bool(facts),
          'all_three_cores':any(all(q['full_bodies_beyond_core']) for q in facts),
          'exact_and_early_cores':any(q['exact'] and all(q['full_bodies_beyond_core'][:2]) for q in facts),
          'exact_and_all_cores':any(q['exact'] and all(q['full_bodies_beyond_core']) for q in facts),
          'exact_all_with_terminal':any(q['exact'] and all(q['full_bodies_beyond_core']) and q['cross'] and q['terminal_holds'] for q in facts),
        }
        for mode,x in groups.items():
            tally[mode+'/'+str(target)]+=x
        if facts:
            cases[row['id']]=dict(symbol=m['symbol'],target=target,groups=groups,evidence=facts)
        if target=='S' or groups['exact_all_with_terminal']:
            best=sorted(facts,key=lambda q:(q['exact'],sum(q['full_bodies_beyond_core']),min(q['strengths'])),reverse=True)[:3]
            print(m['symbol'],target,len(facts),groups,best,flush=True)
    scope.save_once(HERE/'开发退回核心.json',dict(role='development',scope=scope.sha(scope.ACTIVE),
        code=scope.sha(Path(__file__)),base=scope.sha(BASE),count=dict(tally),cases=cases))
    print(dict(tally),flush=True)


if __name__=='__main__':
    run()
