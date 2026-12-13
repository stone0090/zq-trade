"""Nominate a PT-only earlier start from complete tests at a price actually cleared."""
from collections import Counter
from pathlib import Path
from statistics import median
import runpy

HERE=Path(__file__).resolve().parent
TARGET=HERE.parent
PREV=TARGET/'较早已确认的实际穿价/开发取证.py'
start=runpy.run_path(str(PREV))
scope,guard,phase=(start[k] for k in ('scope','guard','phase'))
normalize,measure=(start[k] for k in ('normalize','measure'))
BASE=TARGET/'研究库完整增量-membership.json'
CURRENT=TARGET/'低位试探与原平台/开发取证.py'
membership=runpy.run_path(str(CURRENT))


def rows(role):
    checkpoint=scope.read(BASE)
    evidence=CURRENT.parent/(role+'实际入口整链.json')
    assert scope.sha(evidence)==checkpoint['proof_files'][role]
    changed=scope.read(evidence)['changed']
    for row,p,r in membership['rows'](role):
        i=row['id']
        yield row,changed.get(i,p),None if i in changed else r


def completed(episode):
    return [x for x in episode['standard'] if x['era']==episode['final_era']]


def nominate(data,p,r,range_model):
    a,z=r['prelaunch']
    launch=r['launch']
    at,side=p['bar'],p['direction']
    context=phase['Context'].freeze(data,at,side)
    assert phase['digest'](context.dataset)==p['entry_sha']
    sign=1 if side=='long' else -1
    raw=context.dataset['bars']
    bars=normalize(raw,side)
    lo,hi=sorted(sign*x for x in r['band'])
    unit=median(b['High']-b['Low'] for b in bars[max(a,z-63):z+1])
    if unit<=0 or hi<=lo or len(completed(measure(bars[a:z+1],(lo,hi),unit)))>=3:
        return None
    width=hi-lo
    body=[(k,bars[k]['Open'],bars[k]['Close']) for k in range(launch,at+1)
          if bars[k]['Close']>bars[k]['Open']]
    all_levels=sorted({b['High'] for b in bars[:a] if b['High']>hi},reverse=True)
    for x in all_levels:
        quote=(x,x+width)
        passed=[k for k,o,c in body if o<=x and c>quote[1]]
        if not passed or bars[at]['Close']<=quote[1]:
            continue
        tests=completed(measure(bars[:z+1],quote,unit))
        if len(tests)<3 or not any(e['away']<a for e in tests) or not any(e['first']>=a for e in tests):
            continue
        # Anchor to an unambiguously closed past reaction, never to a
        # reference starting candle. The later span must recover the same visits.
        actual=tuple(e['peak'] for e in tests)
        for l in sorted({e['first'] for e in tests if e['away']<a},reverse=True):
            ahead=bars[l:z+1]
            if len(ahead)<90:
                continue
            linked=phase['facts'](raw,l,a,z)
            if not (phase['closed_before_boundary'](linked) and phase['compare'](range_model,{'evidence':linked}) is True):
                continue
            local=completed(measure(ahead,quote,unit))
            conditional=[e for e in local if e['peak']+l in actual]
            if len(conditional)<3 or not any(e['away']+l<a for e in conditional) or not any(e['first']+l>=a for e in conditional):
                continue
            chosen=conditional[-3:]
            if not any(e['away']+l<a for e in chosen):
                old=[e for e in conditional if e['away']+l<a][-1]
                chosen=[old,*conditional[-2:]]
            strength=min((min(quote[1],ahead[e['peak']]['High'])-ahead[e['away']]['Close'])/unit for e in chosen)
            if strength<=0:
                continue
            return dict(band=sorted(sign*q for q in quote),events=chosen,
                  span=[l,z],weakest_retreat=strength,actual_crossing=passed,
                  absolute_peaks=[l+e['peak'] for e in chosen],preexisting_start=a)
    return None


def run():
    rules=scope.read(phase['PAIR_LOCK'])
    tally=Counter()
    evidence={}
    for row,p,r in rows('development'):
        if not r or p['grades']['pt']!='B':
            continue
        label=next((q['reference'] for q in row['reference']['cells'] if q['dim']=='pt'
                     and (q['at'],q['side'],q['input_sha'])==guard['point'](p)),None)
        m=row['dataset']
        cluster='|'.join((m['market'],m['symbol'].upper(),row['cluster']))
        answer=nominate(m,p,r,rules['groups'][cluster])
        tally['eligible/'+str(label)]+=1
        if answer:
            tally['nominated/'+str(label)]+=1
            evidence[row['id']]=dict(symbol=m['symbol'],target=label,proof=answer)
        if answer or label=='A':
            print(m['symbol'],label,answer,flush=True)
    scope.save_once(HERE/'开发实际穿价起点-归属后.json',dict(role='development',scope=scope.sha(scope.ACTIVE),
        base=scope.sha(BASE),code=scope.sha(Path(__file__)),phase=scope.sha(phase['PAIR_LOCK']),
        cases=evidence,counts=tally))
    print(dict(tally),flush=True)


if __name__=='__main__':
    run()
