"""Evaluate an impulse together with the subsequent uninterrupted adjustment."""
import argparse
from collections import defaultdict, Counter
from pathlib import Path

import numpy as np
from sklearn.metrics import roc_auc_score

from evaluate_v3_frozen import fingerprint, read, save
from v5_prior_release import fit, prior_runs


def adjustment(bars, launch, side, start, end):
    sign = 1 if side == 'long' else -1
    high_key, low_key = ('High','Low') if sign == 1 else ('Low','High')
    high, low, close, op = bars[high_key], bars[low_key], bars['Close'], bars['Open']
    hi, lo, c = high[start:end+1],low[start:end+1],close[start:end+1]
    rest = close[end+1:launch]
    unit = max(float(np.median(high[max(0,launch-80):launch]-low[max(0,launch-80):launch])),1e-7)
    height=max(hi[-1]-lo[0],unit)
    after_low=low[end+1:launch]
    after_high=high[end+1:launch]
    prior=close[max(0,start-16):start]
    tail=rest[-min(8,len(rest)):]
    first=rest[:min(6,len(rest))]
    draw=np.maximum.accumulate(hi)-lo
    depth=(hi[-1]-np.min(after_low))/height
    prior_running_high=np.maximum.accumulate(np.r_[hi[-1],after_high])[:-1]
    broke=rest>prior_running_high+unit*.25
    pause=(np.abs(rest[1:]-rest[:-1])<unit*.5) if len(rest)>1 else [False]
    return [np.max(draw)/height, np.mean(draw/height), (np.median(first)-np.median(tail))/height,
            (hi[-1]-np.median(tail))/unit, (np.max(after_high)-hi[-1])/height,
            np.std(rest)/height, np.ptp(tail)/height, np.mean(pause),
            np.mean(broke), np.log1p(np.sum(broke)), float(depth),
            (c[-1]-np.mean(prior))/height if len(prior) else 0,
            (c[-1]-op[start])/unit/np.sqrt(len(c)),
            (hi[-1]-np.max(hi[:-1]))/unit if len(c)>1 else (c[-1]-op[start])/unit,
            np.mean(rest>lo[0]), (np.median(rest)-lo[0])/height]


def load_spans(path):
    return {n:(a,b) for n,a,b in (map(int,row.split()) for row in path.read_text().splitlines())}


def run(study, source, trial):
    meta={r['n']:r for r in read(study/'manifest.json')}
    markets=read(source/'读图行情.json')
    dev=load_spans(trial/'SF先行段坐标监督.tsv')
    dev[103]=(560,564)
    del dev[146]
    val=load_spans(trial/'SF末次调整留出坐标.tsv')
    assert not set(dev)&set(val)
    labels={**dev,**val}
    charts=[]
    for cell in read(study/'full-visits-cells.json'):
        if cell['dim']!='sf':
            continue
        n=cell['n']; stage=cell['reference']; target=labels.get(n); m=meta[n]
        if not target and stage!='1st':
            continue
        if target:
            assert stage=='2nd' and (n in dev)==(m['split']=='development')
            assert target[1]<cell['at']
        data=markets[str(n)];bars=data['bars'][:cell['at']+1]; side=cell['side']
        assert fingerprint({**data,'bars':bars,'cutoff':bars[-1]['time']})==cell['input_sha']
        launch,runs=prior_runs(bars,side)
        sign=1 if side=='long' else -1
        price={k:sign*np.array([b[k] for b in bars]) for k in ('High','Low','Close','Open')}
        extended=[(a,b,x+adjustment(price,launch,side,a,b)) for a,b,x in runs]
        profile=read(trial/f'前置修正组合回放/predictions/{n:03}.json')['profile']
        charts.append(dict(n=n, profile=profile,cluster=m['cluster'],split=m['split'],
                           target=target,launch=launch,at=cell['at'],sha=cell['input_sha'],
                           correct=[bool(target and abs(a-target[0])<=3 and abs(b-target[1])<=3) for a,b,_ in runs],
                           plain=runs, adjusted=extended))
    counts=defaultdict(Counter);out=[]
    for arm in ('plain','adjusted'):
        dataset=[{**r,'runs':r[arm]} for r in charts]
        for profile in sorted({r['profile'] for r in charts}):
            allowed=set(read(study/'profiles-visits'/f'{profile}.json')['train_clusters'])
            head=fit([r for r in dataset if r['cluster'] in allowed and r['split']=='development'])
            for r in dataset:
                if r['profile']!=profile:continue
                assert r['cluster'] not in allowed
                scores=head.predict_proba([v[2] for v in r['runs']])[:,1]
                ix=np.argsort(-scores,kind='stable')
                pick=int(ix[0])
                state=counts[arm+'/'+r['split']]
                row={k:v for k,v in r.items() if k not in ('correct','plain','adjusted','runs')}
                row.update(arm=arm,pick=r['runs'][pick][:2],score=float(scores[pick]),
                           hit=r['correct'][pick],top3=any(r['correct'][i] for i in ix[:3]))
                if r['target']:
                    state.update(second=1, available=int(any(r['correct'])), hit=int(row['hit']), top3=int(row['top3']))
                else:
                    state.update(first=1)
                out.append(row)
        for split in ('development','validation'):
            rows=[r for r in out if r['arm']==arm and r['split']==split]
            counts[arm+'/'+split]['stage_auc']=float(roc_auc_score([bool(r['target']) for r in rows],[r['score'] for r in rows]))
    save(trial/'SF末次调整归属回放.json',dict(counts=counts,rows=out))
    print(dict(counts))


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for key in ('study','source','trial'):p.add_argument(key,type=Path)
    run(**vars(p.parse_args()))
