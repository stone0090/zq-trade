"""Challenge a narrow parent by looking for an accepted early rail before the age cutoff."""
from collections import Counter
import json
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
F = HERE.parent/'20261201_DL双边复核'
sys.path.insert(0, str(F))
from 分段估算独立根数 import inputs
from 缺口与实体价层 import reviewed
from 足长往返成对 import newer
from 本轮基线 import BASE, SUPPLEMENT, read, points


def supported_cohorts():
    yield from inputs()
    yield from reviewed()
    yield from newer()
    baseline={r['symbol']:r for r in read(F/'宽窗实证结构取证.json') if r['matched']}
    for r in read(F/'宽窗实证裸图输入.json'):
        sym=r['symbol']
        if sym not in baseline:
            continue
        k=baseline[sym]
        yield dict(id=r['prefix']['sha256'], role='wide-prospective', symbol=sym,
                   dataset=r['prefix']['dataset'], end=r['end'], prior=k['prediction'],
                   truth=k['truth'])
    bank={r['prefix']['sha256']:r['prefix']['dataset'] for r in read(BASE/'平台补证候选.json')}
    # Include earlier positives as development controls. The recorded grades
    # below are before this proof, never joined by an instrument name at runtime.
    for r in read(SUPPLEMENT/'足长补证冷算.json')['rows']:
        t,s,grade=r['target']
        p=r['prediction']
        if points(p)==(t,s,r['id']):
            yield dict(id=r['id'], role='early-wide-reviewed', symbol=r['symbol'],
                       dataset=bank[r['id']], end=r['end'], prior=p['grades']['dl'], truth=grade)


def crossing(mask):
    selected=np.flatnonzero(mask & np.r_[mask[1:],False])
    return int(selected[0]) if len(selected) else None


def evidence(bars, end):
    q=end-89
    if q<15:
        return {}, None
    start=q-15
    candles=np.array([[r[k] for k in ('Open','High','Low','Close')] for r in bars[start:end+1]])
    body=candles[:,(0,3)].mean(axis=1)
    unit=float(np.median((candles[:,1]-candles[:,2])[-90:]))
    if unit<=0:
        return {},None
    diagnostics=Counter()
    candidates=[]
    for sign in (1,-1):
        price=sign*body
        floor,roof=np.quantile(price[-60:],[.1,.9])
        width=roof-floor
        if width<3*unit:
            continue
        for i in range(16):
            band=price[i:i+5]
            anchor=float(np.median(band))
            if np.max(band)-np.min(band)>2*unit:
                continue
            diagnostics['early_cluster']+=1
            pad=max(unit,width/4)
            if abs(anchor-floor)>pad:
                continue
            diagnostics['at_later_rail']+=1
            after=price[i:]
            if np.min(after)<anchor-unit:
                continue
            diagnostics['no_lower_paid_leg']+=1
            reach=crossing(after>=roof-unit)
            if reach is None:
                continue
            diagnostics['other_side']+=1
            enter=i+reach+2
            first=max(enter,len(price)-30)
            ret=crossing(price[first:]<=floor+unit)
            if ret is None:
                continue
            diagnostics['returned_late']+=1
            candidates.append(dict(anchor=start+i,count=end-(start+i)+1,
                                other_side=start+i+reach, returned=start+first+ret,
                                band=sorted((float(sign*floor),float(sign*roof))),
                                early_paid=sign*anchor, unit=unit, sign=sign))
    return dict(diagnostics),max(candidates,key=lambda r:r['count'],default=None)


def main():
    roster=list({r['id']:r for r in supported_cohorts()}.values())
    score=Counter()
    changes=[]
    probes=[]
    for r in roster:
        role=r['role']
        fields={k:r[k] for k in ('id','role','symbol','prior','truth')}
        measured,witness=evidence(r['dataset']['bars'],r['end'])
        if role!='development':
            probes.append(fields|dict(stages=measured,witness=witness))
        score[role+'/n']+=1
        if r['prior']!='C':
            continue
        score[role+'/C']+=1
        if witness:
            score[role+('/gain' if r['truth']=='S' else '/loss')]+=1
            changes.append(fields|dict(witness=witness))
    with (HERE/'左端先止跌预检.json').open('x') as f:
        json.dump(dict(scores=dict(score),changes=changes,probes=probes),f,ensure_ascii=False,
                  allow_nan=False,indent=2)
    print(dict(score),flush=True)
    print([(r['symbol'],r['role'],r['truth']) for r in changes],flush=True)


if __name__=='__main__':
    main()
