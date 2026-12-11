"""Replay standard entries on their visible prefix; never give model a GT window."""
import argparse
from pathlib import Path
import numpy as np

from evaluate_v3_frozen import analyze, fingerprint, read, save, validate_input

DIMS = ('dl','pt','lk','sf','ty','dn')
VALUES = {'S','A','B','C','1st','2nd','3rd'}


def features(bars, side, actual_span):
    sign = 1 if side == 'long' else -1
    # Final candle is the observed event; identify prior balance without its high or low.
    close = sign*np.array([b['Close'] for b in bars[:-1]])
    high = sign*np.array([b['High' if sign==1 else 'Low'] for b in bars[:-1]])
    low = sign*np.array([b['Low' if sign==1 else 'High'] for b in bars[:-1]])
    scale = max(float(np.median(high[-90:]-low[-90:])),1e-8)
    out = {}
    anchors = []
    for length in (32,64,96):
        recent=close[-length:]
        floor, ceiling=np.quantile(recent,[.08,.92])
        w=max(ceiling-floor,scale)
        prev=(close < floor-.65*w) | (close > ceiling+.65*w)
        run=np.flatnonzero(prev[:-2]&prev[1:-1]&prev[2:])
        start=int(run[-1])+3 if len(run) else 0
        h,l,c=high[start:],low[start:],close[start:]
        if not len(c):
            h,l,c=high[-1:],low[-1:],close[-1:]
            start=len(close)-1
        anchors.append(start)
        band=np.quantile(h,.90)
        bottom=np.quantile(l,.1)
        width=max(band-bottom,scale)
        touches=[]
        ready=True
        for i,(hi,lo) in enumerate(zip(h,l)):
            if ready and hi>=band-.35*scale:
                touches.append(i)
                ready=False
            elif not ready and hi<band-.35*scale and lo<band-max(1.5*scale,.18*width):
                ready=True
        prefix='w'+str(length)+'_'
        out.update({prefix+'count':len(c),prefix+'visits':len(touches),
                    prefix+'width':float(width/scale),prefix+'tail':float((band-np.median(c[-8:]))/width),
                    prefix+'tail_drift':float((np.median(c[-8:])-np.median(c[-28:-8] if len(c)>8 else c))/width),
                    prefix+'crossing':float((sign*bars[-1]['Close']-band)/width),
                    prefix+'contact_span':touches[-1]-touches[0] if touches else 0})
    out['v3_count']=actual_span[1]-actual_span[0]+1 if actual_span else 0
    return out, anchors


def collect(source, out):
    ds_by_n=read(source/'读图行情.json')
    cases={r['n']:r for r in read(out/'manifest.json')}
    for line in (out/'入口索引.txt').read_text().splitlines():
        if not line or line.startswith('#'):
            continue
        n,endpoint=map(int,line.split())
        case=cases[n]
        ds=ds_by_n[str(n)]
        validate_input({'dataset':ds,'sha256':case['sha']})
        side='long' if endpoint>=0 else 'short'
        bars=ds['bars'][:abs(endpoint)+1]
        assert bars[-1]['id']==abs(endpoint)
        ds={**ds,'bars':bars,'cutoff':bars[-1]['time']}
        frozen={'dataset':ds,'sha256':fingerprint(ds)}
        pred=analyze(frozen,side)
        numeric,anchors=features(bars,side,pred['structure']['main'])
        gt=read(source/f'{n:03}_逐维精读.json')
        assert fingerprint(gt)==case['annotation_sha']
        save(out/'entries'/f'{n:03}.json', dict(
            n=n,symbol=case['symbol'],cluster=case['cluster'],split=case['split'],source_sha=case['sha'],
            input_sha=frozen['sha256'],endpoint=abs(endpoint),side=side,cutoff=ds['cutoff'],features=numeric,
            candidate_starts=anchors,main=pred['structure']['main'],grades=pred['grades'],
            reference={k:gt[k+'_grade'] for k in DIMS}))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',type=Path)
    parser.add_argument('output',type=Path)
    args=parser.parse_args()
    collect(args.source,args.output)
