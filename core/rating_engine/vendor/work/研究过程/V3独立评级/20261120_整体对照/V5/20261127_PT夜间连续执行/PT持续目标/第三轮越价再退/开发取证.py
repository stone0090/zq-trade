"""Observe a later gap-and-rejection outside both established swings in the same PT band."""
from collections import Counter
from pathlib import Path
from statistics import median
import runpy

HERE=Path(__file__).resolve().parent
TARGET=HERE.parent
SOURCE=TARGET/'三轮水平线可达/开发扫描.py'
stage=runpy.run_path(str(SOURCE))
scope,guard,BASE=(stage[k] for k in ('scope','guard','BASE'))
normalize,measure,current=(stage[k] for k in ('normalize','measure','current'))


def witness(market,p,reading):
    a,z=reading['prelaunch']
    assert z<reading['launch']<=p['bar']
    s=1 if p['direction']=='long' else -1
    band=sorted(s*x for x in reading['band'])
    bars=normalize(market['bars'][a:z+1],p['direction'])
    unit=median(b['High']-b['Low'] for b in bars[-64:])
    if unit<=0:
        return None
    proof=measure(bars,band,unit)
    trials=current(proof)
    if len(trials)<3:
        return None
    # Use the fixed sequence of latest confirmed reactions, with the
    # first two defining the proposed range before the third began.
    first,second,third=trials[-3:]
    highs=[bars[x['peak']]['High'] for x in (first,second)]
    lo,hi=sorted(highs)
    settled=max(bars[x['peak']]['Close'] for x in (first,second))
    if settled>lo:
        return None
    eps=max(unit*1e-8,1e-12)
    for k in third['contacts']:
        b=bars[k]
        if k==0 or not (bars[k-1]['Close']<lo-eps and b['Open']>hi+eps and b['Close']<lo-eps):
            continue
        return dict(span=[a,z],quote_lows=sorted((s*lo,s*hi)),
                    peaks=[a+e['peak'] for e in (first,second,third)],third_body=[s*b['Open'],s*b['Close']],
                    third_prior=s*bars[k-1]['Close'],gap_return=a+k,limit_from_first_two=s*lo)
    return None


def run():
    records={}
    tally=Counter()
    for row,p,reading in stage['rows']('development'):
        if not reading or p['grades']['pt']!='A':
            continue
        ref=next((c['reference'] for c in row['reference']['cells'] if c['dim']=='pt'
                and guard['point'](p)==(c['at'],c['side'],c['input_sha'])),None)
        tally[f'eligible/{ref}']+=1
        q=witness(row['dataset'],p,reading)
        if not q:
            continue
        tally[f'proposed/{ref}']+=1
        records[row['id']]=dict(evidence=q,target=ref,symbol=row['dataset']['symbol'])
        print(row['dataset']['symbol'],ref,q,flush=True)
    scope.save_once(HERE/'开发第三轮跳空穿回.json',dict(scope=scope.sha(scope.ACTIVE),role='development',
        source=scope.sha(Path(__file__)),checkpoint=scope.sha(BASE),counts=dict(tally),records=records))
    print(dict(tally),flush=True)


if __name__=='__main__':
    run()
