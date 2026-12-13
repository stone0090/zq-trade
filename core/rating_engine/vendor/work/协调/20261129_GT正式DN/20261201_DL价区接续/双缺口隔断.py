"""A new shelf between two opposite gaps is separate even if older quotes match."""
from collections import Counter
from pathlib import Path
from statistics import median
import json

from 本轮基线 import HERE,extra,previous,read
from 跳过旧沿的回访 import collect
from 冻结评测 import points


def witness(bars,end,at,side):
    q=end-89
    if q<1 or not end<at:
        return None
    mark=1 if side=='long' else -1
    # Reflect only the price geometry. The official selected point and
    # original quotations continue to flow unchanged to the grading engine.
    tops=[mark*r['High' if mark==1 else 'Low'] for r in bars[:at+1]]
    bottom=[mark*r['Low' if mark==1 else 'High'] for r in bars[:at+1]]
    unit=median(tops[i]-bottom[i] for i in range(end-31,end+1))
    if unit<=0:
        return None
    launch=None
    for i in range(end+1,at+1):
        left,right=tops[i-1],bottom[i]
        if right-left>=unit:
            launch=(i,left,right)
            break
    if launch is None:
        return None
    start,lo,hi=launch
    for i in range(end,q,-1):
        other_lo,other_hi=tops[i],bottom[i-1]
        overlap=min(hi,other_hi)-max(lo,other_lo)
        if overlap<unit:
            continue
        # Until the release, actual candle ranges must stay on the new
        # side of the earlier break. A filled gap has a different meaning.
        if other_hi-max(tops[i:start])<unit:
            continue
        if min(bottom[start:at+1])<=max(lo,other_lo):
            continue
        return dict(split=i,prior_gap=[other_lo,other_hi],return_gap=[lo,hi],overlap=overlap,
                    first_release=start,duration=end-i+1,unit=unit)
    return None


def recent():
    x=read(HERE/'较早会话人工登记.json')['refs']
    for f in sorted((HERE/'较早会话行情回执').glob('*.json')):
        row=read(f)
        expected=x.get(row['symbol'])
        if expected is None:
            continue
        p=row['result']['updated']['prediction']
        assert points(p)[:2]==(expected['at'],expected['side'])
        yield dict(id=p['entry_sha'],symbol=row['symbol'],role='earlier',dataset=row['chart'],aligned=True,
                   recorded=expected['dl'],grade=p['grades']['dl'],p=points(p),end=row['end'])


def measure():
    rows=list(collect())+list(recent())
    overrides=read(HERE/'development-同段首破验收.json')['actual']
    table=Counter()
    changes=[]
    for row in rows:
        if row['id'] in overrides:
            continue  # This fixed-coordinate comparison retains the earlier test.
        if row['aligned']:
            table[row['role'],'n']+=1
            table[row['role'],'old']+=row['grade']==row['recorded']
        if row['grade']!='S':
            continue
        t,s,_=row['p']
        observed=witness(row['dataset']['bars'],row['end'],t,s)
        if observed:
            changes.append({k:row[k] for k in ('id','symbol','role','aligned','recorded','grade')}|
                           dict(witness=observed))
            if row['aligned']:
                table[row['role'],'gain' if row['recorded']=='C' else 'loss']+=1
    scores={'/'.join(k):v for k,v in table.items()}
    print(scores,[(r['symbol'],r['role'],r['recorded']) for r in changes],flush=True)
    with (HERE/'双缺口隔断开发预检.json').open('x') as f:
        json.dump(dict(scores=scores,changes=changes),f,ensure_ascii=False,allow_nan=False,indent=2)


if __name__=='__main__':
    measure()
