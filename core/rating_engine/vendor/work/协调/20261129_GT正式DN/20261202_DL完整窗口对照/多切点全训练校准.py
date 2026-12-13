"""Set separate cut-ownership bounds from full training-only group holdouts."""
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path

import joblib
import numpy as np
from sklearn.isotonic import IsotonicRegression

from 多切点整理归属 import datasets, fit, probes
from 往返特征分来源评分边界 import read, windows, by_scope
from 本轮已验DL基线 import accepted, result
from 独立根数回归留出 import split
from 早期DL入力取证 import inputs
from 形态输入单因素 import CAPTURE
from 旧突破候选回归验收 import write

HERE=Path(__file__).resolve().parent
REPORT=HERE/'多切点全训练校准.json'
WEIGHTS=HERE/'多切点归属模型.joblib'
NATIVE=HERE/'新来源早期真实输入.json'


def probability(model, d):
    raw=model.predict_proba(d['matrix'])[:,1]
    monotone=IsotonicRegression(y_min=0,y_max=1).fit_transform(d['cuts'],raw)
    at=d['cuts'].index(d['q'])
    return float(monotone[at]), dict(cuts=d['cuts'], raw=raw.tolist(),
                                monotone=monotone.tolist(), q=d['q'])


def source_group(counts):
    return str(by_scope(counts))


def observed_rows():
    rows,baseline=accepted('development')
    data={r['id']:r for r in read(CAPTURE)['rows'] if r['role']=='development'}
    for r in rows:
        k=r['id']
        old=result(baseline[k])
        pair=data.get(k)
        if pair is None or old[:3]!=tuple(pair['point']):
            continue
        chart=r['dataset']
        x=probes(chart,old)
        if x is None:
            continue
        symbol,market=chart['symbol'],chart['market']
        yield dict(id=k, symbol=symbol, market=market, grade=old[-1], group=market+'/'+symbol,
                   role='development', point=old[:3], **x)


def main():
    labeled, outsiders, _=datasets()
    training=list(observed_rows())
    counts=windows()
    scores=defaultdict(Counter)
    tested=defaultdict(lambda:defaultdict(dict))
    for fold, test, skip in split(training, []):
        known=[r for r in labeled if r['group'] not in skip]
        model=fit(known,'multiple_cuts')
        assert not {r['group'] for r in known} & {r['group'] for r in test}
        for row in test:
            p,_=probability(model,row)
            k=row['id']
            g=source_group(counts[k])
            old=tested[g][row['grade']].get(k,[])
            tested[g][row['grade']][k]=[*old,p]
            scores[fold].update(n=1,correct=(p>=.5)==(row['grade']=='S'))
    limits={}
    for group,entries in tested.items():
        true_s=[min(x) for x in entries['S'].values()]
        true_c=[max(x) for x in entries['C'].values()]
        limits[group]=dict(short=min(true_s) if len(true_s)>=10 else None,
                           long=max(true_c) if len(true_c)>=10 else None,
                           n_s=len(true_s),n_c=len(true_c))
    model=fit(labeled,'multiple_cuts')
    early={r['id']:r['before_text'] if 'before_text' in r else r['prior']
           for r in read(CAPTURE)['rows'] if r['role']!='development'}
    early.update({r['id']:r['stage'] for r in read(NATIVE)['rows']})
    ledger=[]
    for row in outsiders:
        k=row['id']
        if k not in early or k not in counts:
            continue
        p, info=probability(model,row)
        g=source_group(counts[k])
        lim=limits[g]
        previous=early[k]
        updated=propose(previous,p,lim)
        truth=row['grade']
        ch=updated!=previous
        tally=scores[row['role']]
        tally.update(n=1,changed=ch,gain=ch and updated==truth,loss=ch and previous==truth)
        if ch:
            ledger.append({field:row[field] for field in ('id','symbol','grade','point','role')} |
                 dict(previous=previous,updated=updated,estimate=p,group=g,reason=info))
            print(row['symbol'],truth,previous,updated,round(p,4),g,flush=True)
    with WEIGHTS.open('xb') as f:
        joblib.dump(model,f)
    files=(Path(__file__),Path(probes.__code__.co_filename),CAPTURE,NATIVE)
    write(REPORT,dict(limits=limits,scores=scores,changes=ledger,
              inputs={str(p):sha256(p.read_bytes()).hexdigest() for p in files}))
    print(limits,dict(scores),flush=True)


def propose(grade, p, bounds):
    if grade=='S' and bounds['short'] is not None and p<bounds['short']:
        return 'C'
    if grade=='C' and bounds['long'] is not None and p>bounds['long']:
        return 'S'
    return grade


if __name__=='__main__':
    main()
