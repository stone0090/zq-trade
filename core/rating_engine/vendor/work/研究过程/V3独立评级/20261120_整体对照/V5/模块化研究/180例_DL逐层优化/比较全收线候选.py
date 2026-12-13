from collections import Counter, defaultdict
import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from threadpoolctl import threadpool_limits
from 核验自动DL import ROOT, STUDY, HERE, read, save, digest


def quote_matrix(data):
    bars = data['bars']
    o, h, l, c, v = (np.array([b[k] for b in bars]) for k in ('Open','High','Low','Close','Volume'))
    at = np.arange(64, len(bars))
    body = c[at]-o[at]
    spread = np.maximum(h[at]-l[at], np.abs(c[at])*1e-9)
    matrices = []
    for side in (1, -1):
        columns = [np.log1p(len(bars)-1-at), side*body/spread,
                   side*(2*c[at]-h[at]-l[at])/spread]
        for w in (4,16,64):
            # Prior bars exclude the assessed candle.
            high = np.lib.stride_tricks.sliding_window_view(h,w)[at-w].max(axis=1)
            low = np.lib.stride_tricks.sliding_window_view(l,w)[at-w].min(axis=1)
            width = np.maximum(high-low, np.abs(c[at])*1e-9)
            av = np.lib.stride_tricks.sliding_window_view(v,w)[at-w].mean(axis=1)
            columns.extend([side*(2*c[at]-high-low)/width, side*(c[at-1]-c[at-w])/width,
                            side*body/width, np.log1p(v[at]/np.maximum(av,1.))])
        matrices.append(np.column_stack(columns))
    clocks = [(int(a),s) for s in ('long','short') for a in at]
    features = np.concatenate(matrices)
    assert np.isfinite(features).all() and len(clocks)==len(features)
    return clocks, features


def fit_ranker(cases,training,refs):
    xs=[];ys=[];weights=[]
    for j in training:
        t=cases[j]; target=(refs[j]['at'],refs[j]['side'])
        if target not in t['clocks']:
            continue
        y=np.zeros(len(t['clocks']),dtype=int);y[t['clocks'].index(target)]=1
        xs.append(t['x']);ys.append(y);weights.append(np.where(y==1,1.,1./(len(y)-1)))
    estimator=HistGradientBoostingClassifier(max_iter=60,max_leaf_nodes=7,min_samples_leaf=15,
         l2_regularization=1,learning_rate=.1,early_stopping=False,random_state=0)
    estimator.fit(np.vstack(xs),np.concatenate(ys),sample_weight=np.concatenate(weights))
    return estimator


def main():
    meta = read(HERE/'正式180例清单.json')
    picks = read(HERE/'仅行情入口提案.json')
    market = read(STUDY.parents[1]/'GT独立判图/20261120_全库复判/读图行情.json')
    profile = read(STUDY/'learned-events.json')
    refs = {c['n']:c for c in read(STUDY/'full-visits-cells.json') if c['dim']=='dl'}
    cases = {}
    for m in meta:
        n=m['n'];k=str(n)
        assert digest(market[k])==m['sha']
        clocks, x = quote_matrix(market[k])
        idx={point:i for i,point in enumerate(clocks)}
        menu=[idx[tuple(pt)] for pt in picks[k]['menu'] if tuple(pt) in idx]
        assert len(menu)==len(picks[k]['menu'])
        cases[n] = dict(meta=m,clocks=clocks,x=x,menu=menu,profile=profile[k]['profile'])
    val={m['cluster'] for m in meta if m['split']=='validation'}
    fitted={}; decisions={}; evidence={}
    for n,case in cases.items():
        m=case['meta']; fold=case['profile']
        key=fold,m['symbol']
        allowed=set(read(STUDY/'profiles-visits'/f'{fold}.json')['train_clusters'])
        training=tuple(j for j,t in cases.items() if t['meta']['cluster'] in allowed-val
                       and t['meta']['split']=='development' and t['meta']['symbol']!=m['symbol'])
        assert m['cluster'] not in {cases[j]['meta']['cluster'] for j in training}
        if training not in fitted:
            fitted[training]=fit_ranker(cases,training,refs)
        probs=fitted[training].predict_proba(case['x'])[:,1]
        menu=case['menu']; best=int(np.argmax(probs))
        short=menu[int(np.argmax(probs[menu]))]
        decisions[str(n)]={'original':picks[str(n)]['arms']['base'],'menu':case['clocks'][short],
                           'dense':case['clocks'][best]}
        evidence[str(n)]=dict(profile=fold,training=training,candidates=len(probs))
    save('全收线仅行情选择与训练来源.json',dict(decisions=decisions,evidence=evidence))
    counts=defaultdict(Counter); pairs=defaultdict(list)
    for n,t in cases.items():
        k=str(n); split=t['meta']['split']; d=decisions[k]
        target=(refs[n]['at'],refs[n]['side'])
        old=tuple(d['original'])==target; contained=list(target) in picks[k]['menu']
        for g in ('all',split):
            s=counts[g];s['total']+=1;s['dense_eligible']+=target in t['clocks'];s['menu_eligible']+=contained
            s['extended_eligible']+=contained or tuple(d['dense'])==target
            for arm,point in d.items():
                ok=tuple(point)==target;s[arm]+=ok
                if (ok!=old) and g!='all':
                    pairs[g+'/'+arm+('/新增' if ok else '/退步')].append(n)
        if not contained and tuple(d['dense'])==target:
            pairs['找回菜单外入口'].append(n)
    save('全收线候选源外对照.json',dict(counts=counts,changes=pairs))
    print(dict(counts))


if __name__=='__main__':
    with threadpool_limits(limits=2):
        main()
