"""Generate admissible alternate bands from the same three exact turning prices."""
from collections import Counter
from itertools import product
from pathlib import Path
from statistics import median
import runpy
import sys

HERE=Path(__file__).resolve().parent
NIGHT=HERE.parents[1]
SOURCE=HERE.parent/'同轮价带裁决/相同试价提名.py'
sealed=runpy.run_path(str(SOURCE))
scope=sealed['scope']; guard=sealed['guard']; shape=sealed['m']
measure,normalize,current=shape['measure'],shape['normalize'],shape['current']


def alternatives(candles,side,band):
    rows=normalize(candles,side)
    if len(rows)<7:
        return []
    unit=median(b['High']-b['Low'] for b in rows[-64:])
    if unit<=0:
        return []
    s=1 if side=='long' else -1
    lo,hi=sorted(s*x for x in band)
    if hi<=lo:
        return []
    reference=current(measure(rows,(lo,hi),unit))[-3:]
    if len(reference)<3:
        return []
    exact=[c['peak'] for c in reference]
    # Only levels actually printed in the current reactions, along with the
    # automatic endpoints. One edge is the touch and the other is the settle.
    indices={i for reaction in reference for i in reaction['contacts']}
    lower={lo}|{rows[i]['High'] for i in indices if lo<=rows[i]['High']<=hi}
    upper={hi}|{max(rows[i]['Open'],rows[i]['Close']) for i in indices
                if lo<=max(rows[i]['Open'],rows[i]['Close'])<=hi}
    upper|={rows[k]['High'] for k in exact if lo<=rows[k]['High']<=hi}
    accepted={}
    for a,b in product(sorted(lower),sorted(upper)):
        if a>b or (a,b)==(lo,hi):
            continue
        events=current(measure(rows,(a,b),unit))[-3:]
        if [e['peak'] for e in events]!=exact:
            continue
        # Require each original contact to remain in the same retest, and
        # at least that retest has observed a closed departure.
        if any(not set(p['contacts'])&set(q['contacts']) for p,q in zip(reference,events,strict=True)):
            continue
        depth=min((rows[e['peak']]['High']-rows[e['away']]['Close'])/unit for e in events)
        if depth<=0:
            continue
        quote=sorted((s*a,s*b))
        center=sum(quote)/2
        offer=dict(band=quote,events=events,weakest_retreat=depth)
        if center not in accepted or quote[1]-quote[0]<accepted[center]['band'][1]-accepted[center]['band'][0]:
            accepted[center]=offer
    if len(accepted)<2:
        return []
    return [accepted[min(accepted)],accepted[max(accepted)]]


def rows(role):
    result=scope.read(HERE.parent/'同轮价带裁决'/(role+'同轮整链.json'))
    assert result['seal']==scope.read(HERE.parent/'同轮价带裁决/同轮两端封存.json')
    updates={k:v['prediction'] for k,v in result['changed'].items()}
    incumbent=sealed['role_data']['incumbent_overrides'](role)
    for row in scope.load_split(role):
        ident=row['id']
        src=scope.read(NIGHT/'PT分档230/行情事实'/role/(ident+'.json'))
        original=src['prediction']
        market=row['dataset']
        assert src['input_sha']==scope.scope.digest(market)
        expected=updates.get(ident,incumbent.get(ident,original))
        reading=src['reading']
        candidate=[]
        if expected==original and reading and original['grades']['pt'] in ('A','B') and original['grades']['dl']=='S':
            a,z=reading['prelaunch']
            assert z<original['bar']
            candidate=alternatives(market['bars'][a:z+1],original['direction'],reading['band'])
        yield row,expected,reading,candidate


def run():
    result={}
    tally=Counter()
    for row,before,read,c in rows('development'):
        if not c:
            continue
        i=row['id']
        ref=next((d for d in row['reference']['cells'] if d['dim']=='pt'),None)
        comparable=(ref and guard['point'](before)==(ref['at'],ref['side'],ref['input_sha']) and
                    guard['record'](row['reference'],before)['prefix']['dl'])
        expected=ref['reference'] if comparable else None
        tally[before['grades']['pt']+'→'+str(expected)]+=1
        result[i]=c
    scope.save_once(HERE/'开发有效报价域.json',dict(scope=scope.sha(scope.ACTIVE),code=scope.sha(Path(__file__)),
        source=scope.sha(SOURCE),counts=dict(tally),role='development',offers=result))
    print(len(result),dict(tally),flush=True)


if __name__=='__main__':
    run()
