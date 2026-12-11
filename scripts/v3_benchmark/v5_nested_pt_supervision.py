"""Train PT grades on cross-fitted market-selected levels, including examples without a quoted price."""
import argparse
from collections import Counter,defaultdict
from pathlib import Path
import joblib
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from evaluate_v3_frozen import LABELS,read,save
from v3_entry_events import RATED
from v5_bound_excursion_replay import prepare,train
from v5_release_eligibility import facts


def evidence(pair,rank):
    opts,unit=pair
    scores=rank.predict([v['x'] for v in opts])
    order=np.argsort(scores);winner=opts[order[0]]
    return [*winner['grade_features'],*winner['x'][:8],len(opts),
            (scores[order[1]]-scores[order[0]]) if len(order)>1 else 0.]


def run(study,source,trial):
    dest=trial/'父结构独立退离与前置否决'
    ref=read(trial/'整理中断与承接/主价带中心及宽度隔离回放.json')['rows']
    parents={r['n']:r for r in read(trial/'开发父窗监督.json')}
    markets=read(source/'读图行情.json')
    manifest=read(study/'manifest.json')
    meta={m['n']:m for m in manifest}
    old={r['n']:r for r in read(trial/'释放可评与止步/前置断层同窗回放.json')['rows']}
    auto=read(trial/'释放可评与止步/断层单路行情结果.json')
    cells=read(study/'full-visits-cells.json')
    stops=read(trial/'按实段学习末端质量/前置否决的同窗审计.json')['rows']
    profiles=read(study/'learned-events.json')
    examples=[];cache={};ctx={}
    for n in meta:
        for k in old[n]['values']:
            v=prepare(markets[str(n)],k,wick=True)
            if v:
                cache[n,k]=v
                at,side=k.split('_')
                bars=markets[str(n)]['bars'][:int(at)+1]
                ctx[n,k]=facts(bars,side)
    for r in ref:
        n=r['n'];par=parents[n];k=f"{par['at']}_long";opts,unit=cache[n,k]
        examples.append(dict(n=n,cluster=r['cluster'],opts=opts,unit=unit,truth=r['arms']['given_both']['band'],
                             target=r['target'],known=r['arms']['given_both']['x']))
    pt=[(c['n'],f"{c['at']}_{c['side']}",c['reference']) for c in cells if c['dim']=='pt' and c['reference'] in ('A','B')
        and meta[c['n']]['split']=='development' and (c['n'],f"{c['at']}_{c['side']}") in cache]
    scores=defaultdict(Counter);output=[]
    for path in sorted((study/'profiles-visits').glob('*.json')):
        groups=set(read(path)['train_clusters'])
        inside=[v for v in pt if meta[v[0]]['cluster'] in groups]
        held=[r for r in manifest if profiles[str(r['n'])]['profile']==path.stem]
        rank=train(examples,groups)[0];design={}
        for blocked in sorted({meta[n]['cluster'] for n,_,_ in inside}):
            inner_rank=train(examples,groups-{blocked})[0]
            for n,k,y in inside:
                if meta[n]['cluster']==blocked:
                    design[n,k]=evidence(cache[n,k],inner_rank)
        for name in ('level','level_and_market'):
            def vector(n,k,main):
                return main+ctx[n,k] if name=='level_and_market' else main
            # Equal prior costs for confusing a viable with a flawed platform.
            clf=make_pipeline(StandardScaler(),LogisticRegression(C=.05,class_weight='balanced',max_iter=600))
            clf.fit([vector(n,k,design[n,k]) for n,k,y in inside],[y for n,k,y in inside])
            if name=='level_and_market':
                joblib.dump(dict(selector=rank,grader=clf,train_sources=sorted(groups)),
                            dest/f'{path.stem}-折外选价及分级.joblib')
            for m in held:
                n=m['n'];assert m['cluster'] not in groups
                stored=old[n];ak=stored['auto'];base=auto[str(n)]['research_horizon']
                p={}
                for k in stored['values']:
                    if (n,k) in cache:
                        x=vector(n,k,evidence(cache[n,k],rank))
                        p[k]=float(clf.predict_proba([x])[0,list(clf.classes_).index('B')])
                for policy in ('direct','corroborated'):
                    response={}
                    for k,v in stored['values'].items():
                        g=v['paired'].copy()
                        if k in p and g['pt'] in ('A','B'):
                            if policy=='direct' or max(p[k],1-p[k])>=.75:
                                g['pt']='B' if p[k]>.5 else 'A'
                        response[k]=g
                    pred=base
                    if base==LABELS['week'] and response[ak]['pt']=='B' and stored['values'][ak]['paired']['pt']!='B':
                        pred=LABELS['fortnight']
                    arm=name+'/'+policy
                    output.append(dict(n=n,arm=arm,profile=path.stem,auto=ak,pred=pred,probs=p,grades=response))
                    for scope in ('all',m['split']):
                        z=scores[arm+'/'+scope];truth=m['group']
                        z.update(n=1,horizon=int(pred==truth),miss=int(pred==LABELS['other']!=truth),
                                 false=int(truth==LABELS['other']!=pred))
                        for c in cells:
                            if c['n']!=n:continue
                            k=f"{c['at']}_{c['side']}";hit=response[k][c['dim']]==c['reference']
                            z.update(cells=1,hit=int(hit),strict=int(hit and k==ak))
                            if c['dim']=='pt':
                                z['PT_'+c['reference']]+=hit
                        for row in stops:
                            if row['n']==n:z['over']+=sum(response[row['key']][d] in RATED for d in row['blocked'])
    assert all(z['cells']==601 and z['n']==182 for k,z in scores.items() if k.endswith('/all'))
    save(dest/'内层折外选价后整库分级.json',dict(usable_dev=len(pt),scores=scores,rows=output))
    print('train',len(pt),[(k,v['horizon'],v['hit'],v['strict'],v['PT_A'],v['PT_B']) for k,v in scores.items() if not k.endswith('/development')])


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for n in ('study','source','trial'):p.add_argument(n,type=Path)
    run(**vars(p.parse_args()))
