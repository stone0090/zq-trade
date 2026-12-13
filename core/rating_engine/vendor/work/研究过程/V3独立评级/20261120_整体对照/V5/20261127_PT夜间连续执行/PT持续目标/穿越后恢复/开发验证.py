"""Measure whether a pierced PT band became a clean barrier again."""
from collections import Counter
from pathlib import Path
from statistics import median
import runpy
import sys

HERE=Path(__file__).resolve().parent
NIGHT=HERE.parents[1]
GUARD=runpy.run_path(str(NIGHT/'55_旧库固定分母与DL逐例锁.py'))
SCOPE=GUARD['scope']
sys.path[:0]=[str(NIGHT/'PT技术验证')]
from pt_full_body_departure import measure
from scripts.v3_benchmark.modular_v5.pt import normalize


def witness(chart, side, reading):
    start,end=reading['prelaunch']
    bars=normalize(chart[start:end+1],side)
    unit=median(q['High']-q['Low'] for q in bars[-64:])
    lo, hi=sorted((1 if side=='long' else -1)*x for x in reading['band'])
    if unit<=0:
        return None
    events=measure(bars,(lo,hi),unit)
    if not events['releases']:
        return None
    last=events['releases'][-1]
    idx=last['confirmed']
    retired=next((k for k in range(idx+1,len(bars))
                  if max(bars[k]['Open'],bars[k]['Close'])<lo),None)
    if retired is None:
        return None
    before, after = [], []
    for trial in events['standard']:
        if trial['away']<last['start'] and trial['era']==last['era']-1:
            before.append(start+trial['peak'])
        if trial['first']>retired and trial['era']==last['era']:
            after.append(start+trial['peak'])
    # Count only completed independent returns following both settled sides.
    # The launch and a directly touching adjacent candle do not count.
    return dict(span=[start,end],out_confirmed=start+idx,returned=start+retired,
                old_reactions=before,new_reactions=after,
                late_reaction_unfinished=bool(events['pending'] and events['pending']['first']>retired))


def trial():
    source=NIGHT/'PT分档230/行情事实/development'
    base=NIGHT/'PT整库验收/合并候选/development'
    cases=[]
    totals=Counter()
    for row in SCOPE.load_split('development'):
        ident=row['id']
        market=row['dataset']
        incumbent=SCOPE.read(base/(ident+'.json'))['prediction']
        previous=SCOPE.read(source/(ident+'.json'))
        assert previous['prediction']==incumbent and previous['input_sha']==SCOPE.scope.digest(market)
        if incumbent['grades']['pt'] not in ('A','B') or not previous['reading']:
            continue
        touches=witness(market['bars'][:incumbent['bar']+1],incumbent['direction'],previous['reading'])
        cell=next((x for x in row['reference']['cells'] if x['dim']=='pt'),None)
        expected=cell['reference'] if (cell and GUARD['point'](incumbent)==
             (cell['at'],cell['side'],cell['input_sha']) and
             GUARD['record'](row['reference'],incumbent)['prefix']['dl']) else None
        prior=incumbent['grades']['pt']
        totals[f'reference/{prior}→{expected}']+=1
        if not touches:
            continue
        totals[f'crossed_and_returned/{prior}→{expected}']+=1
        proposed=(prior=='A' and len(touches['old_reactions'])>=3 and len(touches['new_reactions'])<2)
        if proposed:
            totals[f'proposed/{prior}→{expected}']+=1
            totals['correct_would_regress']+=expected=='A'
            totals['incorrect_would_recover']+=expected=='B'
        cases.append(dict(id=ident, prior=prior, target=expected, proposed=proposed,evidence=touches))
    admitted=totals['incorrect_would_recover']>totals['correct_would_regress']
    SCOPE.save_once(HERE/'开发集穿越恢复.json',dict(scope=SCOPE.sha(SCOPE.ACTIVE),code=SCOPE.sha(Path(__file__)),
        counts=dict(totals),cases=cases,admitted=admitted))
    print(dict(sorted(totals.items())),admitted,flush=True)


if __name__=='__main__':
    trial()
