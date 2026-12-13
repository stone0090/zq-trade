"""Contrast visits to an old price range with independently confirmed reuse of both rails."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys

import numpy as np

HERE=Path(__file__).resolve().parent
for folder in ('缺口内新台','往返归属'):
    sys.path.insert(0,str(HERE.parent/('20261201_DL'+folder)))
from 旧空档中的新成交 import arithmetic, read, test_cases
from 往返证据 import confirmed_turns


def first_run(flags,after,last,length):
    end=last-length+1
    for left in range(after,end+1):
        if flags[left:left+length].all():
            return left
    return None


def events(paid,unit):
    result=[]
    points=confirmed_turns(paid,1.5*unit)
    for i,(k,quote,s) in enumerate(points):
        stop=points[i+1][0]+1 if i+1<len(points) else len(paid)
        confirmed=np.flatnonzero(s*(quote-paid[k+1:stop])>=1.5*unit)
        if len(confirmed):
            result.append((k,k+1+int(confirmed[0]),float(quote),s))
    return result


def witness(bars,end,direction,*,anchor_mode):
    q=end-89
    if direction not in ('long','short') or q<36:
        return {}
    start=max(0,q-60)
    o,h,l,c=arithmetic(bars[start:end+1],direction).T
    paid=(o+c)/2
    unit=float(np.median((h-l)[-90:]))
    if unit<=0:
        return {}
    q0=q-start
    n=len(paid)
    all_turns=events(paid,unit)
    cap=q0+(22 if anchor_mode=='straddle' else 0)
    early=[t for t in all_turns if t[1]<=cap and t[0]>=q0-38]
    proven={}
    for a,b,d in zip(early,early[1:],early[2:]):
        if a[-1]!=d[-1] or b[-1]==a[-1] or d[1]-a[0]<8 or a[1]>q0:
            continue
        if anchor_mode=='straddle' and d[1]<=q0:
            continue
        if abs(a[2]-d[2])>1.5*unit:
            continue
        low,high=sorted((b[2],(a[2]+d[2])/2))
        spread=high-low
        if spread<3*unit or not low-unit<=paid[q0]<=high+unit:
            continue
        tolerance=min(1.25*unit,.25*spread)
        center=(high+low)/2
        inside=(paid>=low-tolerance)&(paid<=high+tolerance)&(c>=low-tolerance)&(c<=high+tolerance)
        over=(paid>high+tolerance)&(c>high+tolerance)
        under=(paid<low-tolerance)&(c<low-tolerance)
        if not inside[q0]:
            continue
        later=[t for t in all_turns if q0<t[0]]
        reset_hits=[]
        for flag,mask in ((1,over),(-1,under)):
            spans=np.flatnonzero(np.diff(np.r_[False,mask[q0+1:],False]))
            reset_hits.extend((int(stop)+q0,flag,int(left)+q0+1)
                              for left,stop in zip(spans[::2],spans[1::2],strict=True) if stop-left>=5)
        rec=dict(q=q,end=end,rails=[float(low),float(high)],unit=unit,
                 initial=[a[0]+start,b[0]+start,d[0]+start],
                 confirmed_before=q0-d[1],width=spread/unit)
        latest=max(reset_hits,default=(q0,0,q0))
        if inside[-5:].all() and inside[q0+1:].mean()>=.5:
            proven.setdefault('late_in_area',rec)
        entered=first_run(inside,latest[0]+1,n-1,2)
        if entered is not None and inside[-4:].all():
            # A far-regime test restarts only after actual accepted trades
            # inside, then a trip to each rail followed by a move off it.
            rail_tests=[]
            for turn_index,turn in enumerate(later):
                i,ack,quote,edge_sign=turn
                if i<entered:
                    continue
                anchor=high if edge_sign==1 else low
                if abs(anchor-quote)>tolerance:
                    continue
                later_start=later[turn_index+1][0]+1 if turn_index+1<len(later) else n
                later_prices=paid[i+1:max(ack+1,later_start)]
                if not len(later_prices) or not any(edge_sign*(later_prices-center)<0):
                    continue
                rail_tests.append(turn)
            if len(rail_tests)>=2 and len({r[-1] for r in rail_tests})==2:
                tag=dict(rec,last_reset=latest[0]+start,entered=entered+start,
                         later_tests=[r[0]+start for r in rail_tests])
                if latest[1]:
                    proven.setdefault('reconfirmed_after_reset',tag)
                else:
                    proven.setdefault('two_rails_retained',tag)
                proven.setdefault('both_rails_confirmed',tag)
        if latest[1] and entered is None:
            extreme=over if latest[1]==1 else under
            if extreme[-7:].all():
                proven.setdefault('terminal_separation',rec|dict(separation=latest[0]+start))
                # A sustained outside band needs actual turns on both of
                # its rails. A final one-way push remains a different signal.
                more=[x for x in later if x[0]>=latest[2] and extreme[x[0]]]
                if len(more)>=2 and len({t[-1] for t in more})==2:
                    proven.setdefault('new_two_rail_trade',rec|dict(separation=latest[0]+start,
                                            new_pivots=[t[0]+start for t in more]))
    return proven


def recent():
    staged=HERE.parent/'20261201_DL同价正反初判'
    refs=read(staged/'新分歧人工冻结.json')['ref']
    baseline={r['symbol']:r for r in read(staged/'新分歧全行情冷算.json')['docs']}
    for r in read(staged/'新分歧裸图输入.json'):
        sha=r['prefix']['sha256']
        q=baseline[r['symbol']]
        if q['aligned']:
            yield dict(role='new-disagreement',chart=r['full'],entry=(r['at'],r['side'],sha),
                       id=sha,prior=q['before'],truth=refs[sha],e=r['end'])
    staged=HERE.parent/'20261201_DL成交分段'
    refs=read(staged/'同价持续新图人工冻结.json')['ref']
    for r,score in zip(read(staged/'同价持续新图裸图输入.json'),
                       read(staged/'同价持续新图基线回执.json')['docs'],strict=True):
        assert r['symbol']==score['symbol']
        sha=r['prefix']['sha256']
        if score['aligned'] and refs[sha]:
            yield dict(role='new-coverage',chart=r['full'],entry=(r['at'],r['side'],sha),
                       id=sha,prior=score['grade'],truth=refs[sha],e=r['end'])


def run():
    counts=Counter()
    facts=[]
    for r in [*test_cases(),*recent()]:
        role=r['role']
        counts[role+'/n']+=1
        old,want=r['prior'],r['truth']
        if old not in ('C','S') or want not in ('C','S'):
            continue
        counts[role+'/usable']+=1
        obs={}
        for mode in ('before','straddle'):
            facts_by_mode=witness(r['chart']['bars'],r['e'],r['entry'][1],anchor_mode=mode)
            obs.update({mode+'/'+name:value for name,value in facts_by_mode.items()})
        if not obs:
            continue
        for k in obs:
            predicted='C' if k.rsplit('/',1)[-1] in ('new_two_rail_trade','terminal_separation') else 'S'
            status='still-correct' if old==predicted==want else 'unchanged-miss' if old==predicted else (
                'gain' if predicted==want else 'loss')
            counts[f'{role}/{k}/{status}']+=1
        facts.append(dict(symbol=r['chart']['symbol'],id=r['id'],role=role,prior=old,truth=want,
                          observations=obs))
    report=dict(counts=dict(counts),rows=facts,sha=sha256(Path(__file__).read_bytes()).hexdigest())
    with (HERE/'双边确认跨时序消融.json').open('x') as f:
        json.dump(report,f,indent=2,allow_nan=False,ensure_ascii=False)
    print(dict(counts),flush=True)
    print([(r['symbol'],r['role'],r['truth'],r['prior'],list(r['observations'])) for r in facts if
           r['role']!='development' and r['truth']!=r['prior']],flush=True)


if __name__=='__main__':
    run()
