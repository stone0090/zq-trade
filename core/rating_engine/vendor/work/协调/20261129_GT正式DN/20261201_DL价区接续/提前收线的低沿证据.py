"""Measure recurrent acceptance at the inward rail using only settled bars."""
from collections import Counter
import json
from statistics import median

import numpy as np

from 本轮基线 import BASE,HERE,SUPPLEMENT,read,points,expected
from 跳空前未重建收线 import current
from 往返证据 import confirmed_turns
from 跳过旧沿的回访 import collect
from 双缺口隔断 import recent


def witness(bars,end,side):
    q=end-89
    if q<24:
        return None
    values=np.array([[(r['Open']+r['Close'])/2,r['High']-r['Low']] for r in bars[:end+1]])
    unit=median(values[q:end+1,1])
    if unit<=0:
        return None
    d=1 if side=='long' else -1
    left=max(0,q-48)
    curve=d*values[left:end+1,0]
    turns=confirmed_turns(curve,2*unit)
    troughs=[r for r in turns if r[2]==-1]
    for j,first in enumerate(troughs):
        x,p,_=first
        if x+left>q:
            break
        if min(curve[x:])<p-2*unit:
            continue
        repeats=[a for a in troughs[j+1:] if abs(a[1]-p)<=unit]
        if len(repeats)<2 or repeats[-1][0]-x<45:
            continue
        highs=[]
        for one,two in zip([first,*repeats],repeats):
            peak=float(max(curve[one[0]:two[0]+1]))
            if peak-max(one[1],two[1])>=3*unit:
                highs.append((peak,int(np.argmax(curve[one[0]:two[0]+1]))+one[0]+left))
        if len(highs)<2:
            continue
        # The last close must still trade on the same side of these reactions.
        if curve[-1]<p-unit:
            continue
        return dict(first=x+left,last=end,returns=[a+left for a,_,_ in repeats],
                    crests=[b for _,b in highs],unit=unit,inner=d*p)
    return None


def main():
    rows,base=current('development')
    counts=Counter()
    evidence=[]
    def add(symbol,chart,t,s,grade,truth,end,role):
        if grade!='C':
            return
        counts[role+'/n']+=1
        q=witness(chart['bars'],end,s)
        if not q:
            return
        counts[role+('/gain' if truth=='S' else '/loss')]+=1
        evidence.append(dict(symbol=symbol,role=role,old=grade,truth=truth,at=t,end=end,witness=q))
    for r in rows:
        k=r['id'];p=base[k]['prediction'];t,s,_=points(p)
        a=read(BASE/'development-实际结构'/f'{k}.json')
        if points(p)!=expected(a['truth'])[:3] or points(a['live'])!=points(p):
            continue
        add(r['dataset']['symbol'],r['dataset'],t,s,p['grades']['dl'],a['truth']['reference'],
            a['auto']['end'],'development')
    for row in list(collect())+list(recent()):
        if row['role']=='development':
            continue
        t,s,_=row['p']
        add(row['symbol'],row['dataset'],t,s,row['grade'],row['recorded'],row['end'],row['role'])
    bank={r['prefix']['sha256']:r['prefix']['dataset'] for r in read(BASE/'平台补证候选.json')}
    for r in read(SUPPLEMENT/'足长补证冷算.json')['rows']:
        m=bank[r['id']]
        t,s,g=r['target']
        p=r['prediction']
        if points(p)==(t,s,r['id']):
            add(r['symbol'],m,t,s,p['grades']['dl'],g,r['end'],'earlier-reviewed-mature')
    with (HERE/'低沿证据开发及补证.json').open('x') as f:
        json.dump(dict(scores=dict(counts),changes=evidence),f,ensure_ascii=False,allow_nan=False,indent=2)
    print(dict(counts),[(r['symbol'],r['role'],r['truth']) for r in evidence],flush=True)


if __name__=='__main__':
    main()
