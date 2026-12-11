"""Locate a supply edge first, then test whether pre-launch closes held near it."""
import argparse
from collections import Counter,defaultdict
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from evaluate_v3_frozen import LABELS,analyze,fingerprint,read,save
from v3_entry_events import RATED,measure_entry
from v5_bound_excursion_replay import prepare,train


def trace(parent,level):
    h,l,c=np.array([[b[field] for b in parent] for field in ('High','Low','Close')])
    unit=max(float(np.median(h-l)),1e-8)
    scale=max(level-np.quantile(l,.10),unit)
    out=[]
    for span in (len(c)//2,len(c)//4,8):
        q=c[-max(2,span):]
        if len(q)<2: return None
        upper=q>=level-unit
        bottom=q<level-scale/2
        streak=np.diff(np.where(np.r_[True,upper,True])[0])-1
        low=int(np.argmin(q))
        out.extend([(level-np.median(q))/scale, np.mean(upper),np.mean(bottom),
                    np.max(streak)/len(q), (level-min(q))/scale,
                    (q[-1]-q[low])/scale, (len(q)-1-low)/len(q)])
    return out


def run(study,source,trial):
    dest=trial/'父结构独立退离与前置否决'
    meta=read(study/'manifest.json');mm={r['n']:r for r in meta};market=read(source/'读图行情.json')
    targets=read(study/'full-visits-cells.json');by={(c['n'],c['dim']):c for c in targets}
    profiles=read(study/'learned-events.json')
    latest={v['n']:v for v in read(dest/'单路及给定入口计分.json')['details']}
    automatic=read(dest/'单路全库行情推理.json')
    stop_rows=read(trial/'按实段学习末端质量/前置否决的同窗审计.json')['rows']
    viewed={v['cluster'] for v in read(dest/'右肩相对主压力盲图/固定样本.json')}
    quote=read(trial/'整理中断与承接/主价带中心及宽度隔离回放.json')['rows']
    parents={r['n']:r for r in read(trial/'开发父窗监督.json')};samples=[];features={};labels=[]
    for n,m in mm.items():
        ds=market[str(n)]
        assert fingerprint(ds)==m['sha']
        for k in latest[n]['values']:
            v=prepare(ds,k,wick=True)
            if not v:continue
            idx,side=k.split('_');at=int(idx);bars=ds['bars'][:at+1]
            prefix={**ds,'bars':bars,'cutoff':bars[-1]['time']}
            start,end=analyze(dict(dataset=prefix,sha256=fingerprint(prefix)),side)['structure']['main']
            first=len(bars)-int(measure_entry(bars,side)['proposal_bars'])
            parent=bars[start:min(end+1,first)]
            if len(parent)>=8:features[n,k]=(v[0],parent)
        c=by.get((n,'lk'))
        if not c or c['reference'] not in ('A','B','C') or m['split']!='development':continue
        k=f"{c['at']}_{c['side']}"
        if (n,k) in features and all((n,d) in by and by[n,d]['input_sha']==c['input_sha'] and
                    by[n,d]['side']==c['side'] and by[n,d]['reference'] in ok
                    for d,ok in [('dl',('S',)),('pt',('A','B','S'))]):
            labels.append((n,k,c['reference']))
    for r in quote:
        n=r['n'];k=f"{parents[n]['at']}_long"
        opts,unit=prepare(market[str(n)],k,wick=True)
        samples.append(dict(n=n,cluster=r['cluster'],opts=opts,unit=unit,truth=r['arms']['given_both']['band'],
                            target=r['target'],known=r['arms']['given_both']['x']))
    results=[];metrics=defaultdict(Counter)
    def getx(n,k,model,arm):
        opts,parent=features[n,k]
        center=opts[0]['center'] if arm=='fixed' else opts[int(np.argmin(model.predict([v['x'] for v in opts])))]['center']
        return trace(parent,center)
    for f in (study/'profiles-visits').glob('*.json'):
        groups=set(read(f)['train_clusters']);tr=[z for z in labels if mm[z[0]]['cluster'] in groups]
        held=[m for m in meta if profiles[str(m['n'])]['profile']==f.stem]
        rg=train(samples,groups)[0]
        nested={g:train(samples,groups-{g})[0] for g in {mm[n]['cluster'] for n,_,_ in tr}}
        for arm in ('fixed','wick'):
            x={(n,k):getx(n,k,nested[mm[n]['cluster']],arm) for n,k,_ in tr}
            def fitted(rows,positive):
                clf=make_pipeline(StandardScaler(),LogisticRegression(C=.08,class_weight='balanced',max_iter=500))
                return clf.fit([x[n,k] for n,k,y in rows],[y==positive for n,k,y in rows])
            closed=fitted(tr,'C');quality=fitted([z for z in tr if z[-1]!='C'],'A')
            for m in held:
                n=m['n'];assert m['cluster'] not in groups
                ak=latest[n]['auto'];base=automatic[str(n)]['research_horizon'];dec={};prob={}
                for k,g in latest[n]['values'].items():
                    g=g.copy();dec[k]=g
                    if g['lk'] not in ('A','B','C') or g['dl']!='S' or g['pt'] not in ('S','A','B') or (n,k) not in features:continue
                    fx=[getx(n,k,rg,arm)];c=closed.predict_proba(fx)[0,1];a=quality.predict_proba(fx)[0,1]
                    prob[k]=[float(c),float(a)]
                    if g['lk'] not in ('A','B'):continue
                    if c>=.75:
                        g['lk']='C';g.update(dict.fromkeys(('sf','ty','dn'),'不适用'))
                    elif c<.5 and max(a,1-a)>=.75:
                        g['lk']='A' if a>.5 else 'B'
                current=dec[ak];previous=latest[n]['values'][ak];pred=base
                if previous['lk']!=current['lk']:
                    if current['lk']=='C':pred=LABELS['other']
                    elif base==LABELS['week'] and current['lk']=='B':pred=LABELS['fortnight']
                results.append(dict(n=n,arm=arm,pred=pred,auto=ak,decisions=dec,probs=prob))
                for scope in ['all',m['split']]+(['outside_vision'] if m['cluster'] not in viewed else []):
                    z=metrics[arm+'/'+scope];truth=m['group']
                    z.update(n=1,horizon=int(pred==truth),miss=int(pred==LABELS['other']!=truth),false=int(pred!=LABELS['other']==truth))
                    for c in targets:
                        if c['n']!=n:continue
                        k=f"{c['at']}_{c['side']}";hit=dec[k][c['dim']]==c['reference']
                        z.update(cells=1,hit=int(hit),strict=int(hit and k==ak))
                        if c['dim']=='lk':z['LK_'+c['reference']]+=hit
                    for v in stop_rows:
                        if v['n']==n:z['over']+=sum(dec[v['key']][d] in RATED for d in v['blocked'])
    assert all(v['cells']==601 for k,v in metrics.items() if k.endswith('/all'))
    save(dest/'右肩守位整库回放.json',dict(labels=len(labels),stats=metrics,rows=results))
    print(len(labels),[(k,v['horizon'],v['hit'],v['strict'],v['over']) for k,v in metrics.items()])


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ('study','source','trial'):p.add_argument(k,type=Path)
    run(**vars(p.parse_args()))
