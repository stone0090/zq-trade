"""Measure independent reversals inside a possible parent and test the first failed prerequisite."""
import argparse
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from evaluate_v3_frozen import LABELS, fingerprint, read, save
from v3_entry_events import RATED, gated
from v5_onset_rank import arrays
from v5_release_eligibility import facts

GATES = ('dl', 'pt', 'lk', 'sf')
PASS = {'S', 'A', 'B'}
LIVE = {'1st', '2nd'}


def swings(prices, step):
    """Alternating close extrema confirmed only after a close reverses by step."""
    out = []
    lo = hi = 0
    direction = 0
    for i, price in enumerate(prices):
        if direction >= 0 and price > prices[hi]:
            hi = i
        if direction <= 0 and price < prices[lo]:
            lo = i
        if direction >= 0 and prices[hi] - price >= step:
            out.append((hi, 'high', i))
            direction, lo = -1, i
        elif direction <= 0 and price - prices[lo] >= step:
            out.append((lo, 'low', i))
            direction, hi = 1, i
    return out


def excursions(rows, side, wick=False):
    _, high, low, close = arrays(rows, side)
    unit = max(np.median((high - low)[-64:]), 1.e-8)
    vector, candidates = [], []
    for width in (96, 180):
        count = min(width, len(close))
        offset = len(rows)-count
        h, l, c = high[-count:], low[-count:], close[-count:]
        for multiple in (1.5, 3.):
            turns = swings(c, unit*multiple)
            peaks = []
            last_low = 0
            for pivot, kind, confirmed in turns:
                if kind == 'low':
                    last_low = pivot
                elif wick:
                    peak = last_low + int(np.argmax(h[last_low:confirmed+1]))
                    # When the wick coincides with the confirming bar, an intrabar
                    # high-to-close sequence alone does not establish a later retreat.
                    if peak < confirmed and (not peaks or peak > peaks[-1]):
                        peaks.append(peak)
                else:
                    peaks.append(pivot)
            # Adjacent close extrema can share a rounded price. Each reaction still
            # needs a confirmed pullback between the two selected peaks.
            options = []
            for anchor in peaks:
                indices = [i for i in peaks if abs(h[i]-h[anchor])<=unit/2]
                if len(indices)<2:
                    continue
                depths = [(min(h[a],h[b])-min(l[a:b+1]))/unit for a,b in zip(indices,indices[1:])]
                level = float(np.median(h[indices]))
                options.append((len(indices), np.median(depths), indices[-1], indices, level, min(depths)))
            if not options:
                vector.extend([len(peaks), 0, 0, 0, 0, 0, 0, 0])
                continue
            visits, med, end, inds, level, minimum = max(options,key=lambda v:v[:3])
            vector.extend([len(peaks),visits,np.log1p(inds[-1]-inds[0]),np.log1p(count-1-end),
                           np.log1p(med),np.log1p(minimum),(level-c[-1])/unit,np.mean(c<=level)])
            candidates.append(dict(width=width,step=multiple,bars=[int(i+offset) for i in inds],
                                   level=level if side=='long' else -level,min_retreat=float(minimum)))
    return vector,candidates


def known_targets(study,source,rows,cells):
    labels=defaultdict(list)
    for m in rows:
        n=m['n'];doc=read(source/f'{n:03}_逐维精读.json')
        assert fingerprint(doc)==m['annotation_sha']
        dl=cells[n,'dl']
        key=f"{dl['at']}_{dl['side']}"
        def same(d):
            v=cells.get((n,d),{})
            return v.get('input_sha')==dl['input_sha'] and v.get('side')==dl['side']
        g={d:doc[d+'_grade'] for d in GATES}
        labels['dl'].append((n,key,g['dl']=='S'))
        if g['dl']!='S':
            continue
        for d in ('pt','lk'):
            if same(d) and g[d] in PASS|{'C'}:
                labels[d].append((n,key,g[d] in PASS))
        if not all(same(d) and g[d] in PASS for d in ('pt','lk')):
            continue
        if (same('sf') and g['sf'] in LIVE|{'3rd'}) or (doc['sf_note'].strip() and g['sf']=='不适用'):
            labels['sf'].append((n,key,g['sf'] in LIVE))
    return labels


def adjudicate(g,prob):
    result=g.copy()
    if result['dl']=='S' and prob['dl']<.25:
        result['dl']='C'
    if result['dl']=='S':
        for d in ('pt','lk'):
            if result[d] in PASS and prob[d]<.25:
                result[d]='C'
        if all(result[d] in PASS for d in ('pt','lk')) and result['sf'] in LIVE and prob['sf']<.25:
            result['sf']='不适用'
    return gated(result)


def run(study,source,trial):
    dest=trial/'父结构独立退离与前置否决'
    meta=read(study/'manifest.json');market=read(source/'读图行情.json')
    cell_list=read(study/'full-visits-cells.json')
    cells={(c['n'],c['dim']):c for c in cell_list}
    labels=known_targets(study,source,meta,cells)
    baseline={r['n']:r for r in read(trial/'释放可评与止步/前置断层同窗回放.json')['rows']}
    paths=read(trial/'释放可评与止步/断层单路行情结果.json')
    stopped=read(trial/'按实段学习末端质量/前置否决的同窗审计.json')['rows']
    hard={v['n'] for v in read(trial/'完整性与分层.json')['cases'] if v['hard']}
    profiles=read(study/'learned-events.json')
    cal={m['cluster'] for m in meta if m['n'] in (9,52,50,131)}
    xs={};candidates={};ident={}
    for m in meta:
        n=m['n'];data=market[str(n)]
        assert fingerprint(data)==m['sha']
        for key in baseline[n]['values']:
            index,side=key.split('_')
            bars=data['bars'][:int(index)+1]
            prefix={**data,'bars':bars,'cutoff':bars[-1]['time']}
            for c in cell_list:
                if c['n']==n and c['at']==int(index) and c['side']==side:
                    assert fingerprint(prefix)==c['input_sha']
            base=facts(bars,side)
            span,options=excursions(bars[:-1],side)
            xs[n,key]={'facts':base,'excursions':base+span}
            candidates[n,key]=options
            ident[n,key]=(m['symbol'],side,bars[-1]['time'])
    results=[];untrainable=[]
    for path in sorted((study/'profiles-visits').glob('*.json')):
        groups=set(read(path)['train_clusters'])
        train={m['n'] for m in meta if m['split']=='development' and m['cluster'] in groups}
        valid=[m for m in meta if profiles[str(m['n'])]['profile']==path.stem]
        held={ident[n,k] for m in valid for n,k in xs if n==m['n']}
        for arm in ('facts','excursions'):
            models={}
            for d,truth in labels.items():
                records={ident[n,k]:(n,k,y) for n,k,y in truth if n in train and ident[n,k] not in held}
                pairs=list(records.values())
                if len({y for _,_,y in pairs})<2:
                    models[d]=None
                    untrainable.append(dict(profile=path.stem,arm=arm,gate=d,examples=len(pairs)))
                    continue
                model=make_pipeline(StandardScaler(),LogisticRegression(C=.08,max_iter=500))
                models[d]=model.fit([xs[n,k][arm] for n,k,_ in pairs],[y for _,_,y in pairs])
            for m in valid:
                n=m['n'];assert m['cluster'] not in groups
                applied={}
                for k,replay in baseline[n]['values'].items():
                    pred={d:(float(model.predict_proba([xs[n,k][arm]])[0,1]) if model is not None else .5) for d,model in models.items()}
                    applied[k]=dict(prob=pred,grades=adjudicate(replay['paired'],pred))
                auto=paths[str(n)];key=baseline[n]['auto'];g=applied[key]['grades']
                live=g['dl']=='S' and all(g[d] in PASS for d in ('pt','lk')) and g['sf'] in LIVE
                old=auto['research_horizon'];pred=old
                if not live and any(g[d]!=auto['grades'][d] for d in GATES):
                    pred=LABELS['other']
                if live and min(applied[key]['prob'].values())>.5 and pred==LABELS['other']:
                    pred=LABELS['fortnight'] if 'B' in (g['pt'],g['lk']) else LABELS['week']
                results.append(dict(n=n,arm=arm,auto=key,decisions=applied,pred=pred,old=old,state=g,
                                    prices=candidates[n,key]))
    metrics=defaultdict(Counter)
    for v in results:
        n=v['n'];m=next(r for r in meta if r['n']==n)
        scopes=['all',m['split']]+(['outside_calibration'] if m['cluster'] not in cal else [])+(['hard'] if n in hard else [])
        for scope in scopes:
            st=metrics[v['arm']+'/'+scope];truth=m['group'];pred=v['pred'];old=v['old']
            st.update(n=1,horizon=int(pred==truth),false=int(truth==LABELS['other']!=pred),miss=int(pred==LABELS['other']!=truth),
                      gains=int(old!=truth==pred),losses=int(old==truth!=pred))
            for c in cell_list:
                if c['n']!=n: continue
                key=f"{c['at']}_{c['side']}";hit=v['decisions'][key]['grades'][c['dim']]==c['reference']
                st.update(cells=1,hit=int(hit),strict=int(hit and key==v['auto']))
            for stop in stopped:
                if stop['n']==n:
                    st.update(stopped=len(stop['blocked']),over=sum(v['decisions'][stop['key']]['grades'][d] in RATED for d in stop['blocked']))
    for arm in ('facts','excursions'):
        val=metrics[arm+'/all']
        assert (val['n'],val['cells'],val['stopped'])==(182,601,406)
    save(dest/'逐图三段止步对照.json',dict(metrics=metrics,rows=results,untrainable=untrainable))
    print({k:v for k,v in metrics.items() if k.endswith(('/all','/validation'))})


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for name in ('study','source','trial'):p.add_argument(name,type=Path)
    run(**vars(p.parse_args()))
