"""Certify a new paid range after a full market gap at the DL boundary."""
from collections import Counter
import json
from statistics import median

import numpy as np

from 重复低沿与有效上沿 import HERE
from 分段估算独立根数 import inputs
from 本轮基线 import extra,read,points


def witness(bars,end):
    q=end-89
    if q<6:
        return None
    a=np.array([[b[k] for k in ('Open','High','Low','Close')] for b in bars[:end+1]])
    unit=float(median((a[-90:,1]-a[-90:,2])))
    if unit<=0:
        return None
    paid=(a[:,0]+a[:,3])/2
    for sg,top,bottom in ((1,a[:,1],a[:,2]),(-1,-a[:,2],-a[:,1])):
        price=sg*paid
        # An actual wick gap must open first. Judge its lasting reset
        # by the price centers of trades, which may absorb stray wicks.
        for p in range(q+1,end-5):
            if bottom[p]-top[p-1]<unit:
                continue
            old=max(price[q-5:p])
            first_cost=min(price[p:])
            if first_cost-old>=unit:
                return dict(boundary=q,split=p,count=end-p+1,
                            before_price=sg*float(old),after_price=sg*float(first_cost),
                            opening_gap=float(bottom[p]-top[p-1]),unit=unit,side=sg)
    return None


def reviewed():
    doc=read(HERE/'接续反例人工登记.json')['entries']
    rows={r['symbol']:r for r in read(HERE/'接续反例裸图输入.json')}
    for r in (HERE/'接续反例冷算逐条').glob('*.json'):
        cold=read(r)
        name=cold['symbol']
        if not cold['matched'] or name not in doc:
            continue
        p=cold['actual']['updated']['prediction']
        b=rows[name]
        assert points(p)==(b['at'],b['side'],b['prefix']['sha256'])
        yield dict(id=b['prefix']['sha256'],role='recent-reviewed',symbol=name,
                   dataset=b['prefix']['dataset'],end=b['end'],prior=p['grades']['dl'],
                   truth=doc[name][0])


def main():
    roster=list(inputs())+list(reviewed())
    out=[]
    score=Counter()
    for r in roster:
        p=r['prior']
        role=r['role']
        score[role+'/n']+=1
        if p!='S':
            continue
        q=witness(r['dataset']['bars'],r['end'])
        if q:
            score[role+('/gain' if r['truth']=='C' else '/loss')]+=1
            out.append({k:r[k] for k in ('id','role','symbol','truth','prior')}|dict(proof=q))
    with (HERE/'缺口与实体价层开发预检.json').open('x') as f:
        json.dump(dict(scores=dict(score),changed=out),f,ensure_ascii=False,allow_nan=False,indent=2)
    print(dict(score),[(q['symbol'],q['role'],q['truth']) for q in out],flush=True)


if __name__=='__main__':
    main()
