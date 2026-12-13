"""Compare a real break of an inner historical line with the current whole PT band."""
from collections import Counter
from pathlib import Path
from statistics import median
import runpy

HERE=Path(__file__).resolve().parent
TARGET=HERE.parent
PREV=TARGET/'末轮实际触及/逐轮证据.py'
scope_stage=runpy.run_path(str(PREV))
scope,guard=(scope_stage[k] for k in ('scope','guard'))
normalize,measure,current=(scope_stage[k] for k in ('normalize','measure','current'))
BASE=TARGET/'研究库完整增量-late-touch.json'


def rows(role):
    proof=TARGET/'末轮实际触及'/(role+'末轮整链.json')
    assert scope.sha(proof)==scope.read(BASE)['proof_files'][role]
    delta=scope.read(proof)['changed']
    for row,p,r in scope_stage['rows'](role):
        i=row['id']
        yield row,delta.get(i,p),None if i in delta else r


def candidate(bars,q,unit):
    eps=max(unit*1e-8,1e-12)
    crossing=[k for k,b in enumerate(bars)
              if b['Open']<=q+eps and b['Close']>q+eps]
    for k in reversed(crossing):
        # A complete old episode, a visible return, and an independent new
        # episode are separately measured from the same price line.
        back=next((j for j in range(k+1,len(bars)) if bars[j]['Close']<q-eps),None)
        if back is None:
            continue
        before=current(measure(bars[:k],(q,q),unit))
        if len(before)<2:
            continue
        after=current(measure(bars[back+1:],(q,q),unit))
        return dict(cross=k,returned=back,old=[e['peak'] for e in before],
                    rebuilt=[e['peak']+back+1 for e in after],
                    crossed_body=[bars[k]['Open'],bars[k]['Close']])
    return None


def examine(market,p,reading):
    a,z=reading['prelaunch']
    assert z<reading['launch']<=p['bar']
    sign=1 if p['direction']=='long' else -1
    prices=sorted(sign*v for v in reading['band'])
    lo,hi=prices
    frames=normalize(market['bars'][a:z+1],p['direction'])
    unit=median(b['High']-b['Low'] for b in frames[-64:])
    if unit<=0:
        return None
    pts=sorted({lo,hi,(lo+hi)/2}|{b['High'] for b in frames if lo<b['High']<hi})
    facts={}
    levels=[]
    for line in pts:
        proof=candidate(frames,line,unit)
        if not proof:
            continue
        proof['signed_quote']=line
        facts[str(sign*line)]=proof
        if len(proof['rebuilt'])<2:
            levels.append(sign*line)
    return dict(points=len(pts),crossed=facts,failed_rebuild=levels,
                full_outer_failed=(sign*hi in levels),
                different_reconstruction=any(len(d['rebuilt'])>=2 for d in facts.values()),
                window=[a,z])


def run():
    counts=Counter()
    cases={}
    for row,p,r in rows('development'):
        if not r or p['grades']['pt']!='A':
            continue
        label=next((q['reference'] for q in row['reference']['cells'] if q['dim']=='pt' and
            (q['at'],q['side'],q['input_sha'])==guard['point'](p)),None)
        fact=examine(row['dataset'],p,r)
        if not fact:
            continue
        counts['total/'+str(label)]+=1
        for name,condition in (
            ('older_level_broken',bool(fact['crossed'])),('failed_rebuild',bool(fact['failed_rebuild'])),
            ('outer_failed',fact['full_outer_failed']),('some_rebuilt_others_not',
             bool(fact['failed_rebuild']) and fact['different_reconstruction'])):
            counts[name+'/'+str(label)]+=condition
        if fact['crossed']:
            cases[row['id']]=dict(symbol=row['dataset']['symbol'],reference=label,evidence=fact)
        if label=='B' or fact['full_outer_failed']:
            print(row['dataset']['symbol'],label,len(fact['crossed']),len(fact['failed_rebuild']),
                  fact['full_outer_failed'],fact['different_reconstruction'],flush=True)
    scope.save_once(HERE/'开发带内旧位对照.json',dict(scope=scope.sha(scope.ACTIVE),
        source=scope.sha(Path(__file__)),base=scope.sha(BASE),role='development',counts=dict(counts),cases=cases))
    print(dict(sorted(counts.items())),flush=True)


if __name__=='__main__':
    run()
