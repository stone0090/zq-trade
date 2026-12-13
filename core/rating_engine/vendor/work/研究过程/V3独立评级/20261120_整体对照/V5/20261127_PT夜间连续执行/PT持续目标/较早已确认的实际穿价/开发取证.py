"""Find a previously validated PT edge reached for the first time by the frozen launch."""
from collections import Counter
from pathlib import Path
from statistics import median
import runpy

HERE=Path(__file__).resolve().parent
TARGET=HERE.parent
PREV=TARGET/'只移触价内沿/开发取证.py'
previous=runpy.run_path(str(PREV))
scope,guard,normalize,measure=(previous[k] for k in ('scope','guard','normalize','measure'))
phase=runpy.run_path(str(TARGET/'早段端点归属/早窗取证.py'))
BASE=TARGET/'研究库完整增量-touch-inner.json'


def rows(role):
    d=PREV.parent/(role+'内沿整链.json')
    assert scope.sha(d)==scope.read(BASE)['proof_files'][role]
    delta=scope.read(d)['changed']
    for row,p,r in previous['rows'](role):
        i=row['id']
        yield row,delta.get(i,p),None if i in delta else r


def propose(data,p,r,same):
    a,z=r['prelaunch']
    launch=r['launch']
    at,side=p['bar'],p['direction']
    sign=1 if side=='long' else -1
    entry=phase['Context'].freeze(data,at,side)
    assert phase['digest'](entry.dataset)==p['entry_sha']
    raw=entry.dataset['bars']
    bars=normalize(raw,side)
    unit=median(b['High']-b['Low'] for b in bars[max(a,z-63):z+1])
    if unit<=0:
        return None
    old=sorted(sign*x for x in r['band'])
    if len(previous['retained'](measure(bars[a:z+1],old,unit)))>=3:
        return None
    passage=[(k,bars[k]['Open'],bars[k]['Close']) for k in range(launch,at+1) if bars[k]['Close']>bars[k]['Open']]
    supported=[]
    for start,stop in phase['candidate_windows'](entry,[a,z]):
        assert stop==z
        linked=phase['facts'](raw,start,a,z)
        if not (phase['closed_before_boundary'](linked) and phase['compare'](same,{'evidence':linked}) is True):
            continue
        frame=bars[start:z+1]
        for price in sorted({b['High'] for b in bars[start:a]}):
            crossed=[k for k,lo,hi in passage if lo<=price<hi]
            if not crossed or bars[-1]['Close']<=price:
                continue
            tests=previous['retained'](measure(frame,(price,price),unit))
            early=[e for e in tests if start+e['away']<a]
            if len(early)<3 or len(early)!=len(tests):
                continue
            picked=early[-3:]
            if any(b['Close']>price for b in frame[picked[0]['first']:]):
                continue
            retreat=min((price-frame[t['away']]['Close'])/unit for t in picked)
            if retreat<=0:
                continue
            supported.append(dict(band=[sign*price,sign*price],events=picked,weakest_retreat=retreat,
              span=[start,z],old_first=a,actual_crossing=crossed,absolute_trials=[e['peak']+start for e in picked]))
    if not supported:
        return None
    return max(supported,key=lambda q:(sign*q['band'][0],q['span'][0],q['weakest_retreat']))


def run():
    models=scope.read(phase['PAIR_LOCK'])
    tally=Counter()
    results={}
    for row,p,r in rows('development'):
        if not r or p['grades']['pt']!='B':
            continue
        m=row['dataset']
        cohort='|'.join((m['market'],m['symbol'].upper(),row['cluster']))
        x=propose(m,p,r,models['groups'][cohort])
        label=next((c['reference'] for c in row['reference']['cells'] if c['dim']=='pt' and
                  (c['at'],c['side'],c['input_sha'])==guard['point'](p)),None)
        tally['eligible/'+str(label)]+=1
        if x is not None:
            tally['candidate/'+str(label)]+=1
            results[row['id']]=dict(symbol=m['symbol'],reference=label,proof=x)
            print(m['symbol'],label,x,flush=True)
    scope.save_once(HERE/'较早已证开发.json',dict(role='development',scope=scope.sha(scope.ACTIVE),
        code=scope.sha(Path(__file__)),base=scope.sha(BASE),range_model=scope.sha(phase['PAIR_LOCK']),
        counts=dict(tally),cases=results))
    print(dict(tally),flush=True)


if __name__=='__main__':
    run()
