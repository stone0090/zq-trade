"""Full market-only replay and same-clock audit of a PT change including downstream stops."""
import argparse
from collections import Counter,defaultdict
from pathlib import Path

import joblib

from evaluate_v3_frozen import LABELS,analyze,classify,read,save
from v3_entry_events import RATED
from v5_adverse_gap_evidence import unresolved_gap
from v5_bound_excursion_replay import prepare
from v5_gap_market_replay import predict as base_predict
from v5_nested_pt_supervision import evidence
from v5_release_eligibility import facts
from v5_release_stop_replay import observations
from v5_upper_edge_witness import verified_reactions


def review(ds,at,side,grades,head,stop_heads):
    key=f'{at}_{side}'
    old=grades['pt']
    if side!='long' or old not in ('A','B'):
        return grades,{}
    pair=prepare(ds,key,wick=True)
    if not pair:
        return grades,{}
    rows=ds['bars'][:at+1]
    x=evidence(pair,head['selector'])+facts(rows,side)
    classifier=head['grader']
    prob=float(classifier.predict_proba([x])[0,list(classifier.classes_).index('B')])
    new=old
    if max(prob,1-prob)>=.75:
        new='B' if prob>.5 else 'A'
    proof=verified_reactions(ds,key) if old=='A' and new=='B' else None
    if proof: new=old
    updated={**grades,'pt':new};trace=dict(prob=prob,old=old,new=new,witness=proof)
    # The conservative release rule must still run if PT now becomes the first B.
    if new=='B' and old!='B' and grades['lk']!='B' and grades['sf'] in ('1st','2nd'):
        gap=unresolved_gap(rows,side)
        if gap:
            features=observations(rows,side)
            weakest=min(float(model.predict_proba([features[k]])[0,1]) for k,model in stop_heads.items())
            trace.update(gap=gap,release_probability=weakest)
            if weakest<.5:
                updated.update(dict.fromkeys(('sf','ty','dn'),'不适用'))
    return updated,trace


def infer(snapshot,original,stop_heads,pt_head):
    old=base_predict(snapshot,original,stop_heads)
    updated,trace=review(snapshot['dataset'],old['bar'],old['direction'],old['grades'],pt_head,stop_heads)
    horizon=old['research_horizon']
    if old['grades']['sf']!=updated['sf'] and (old['recovered'] or old['horizon_source']=='located_event_to_close'):
        at_close=analyze(snapshot,'auto')
        horizon=LABELS[classify(at_close['grades'],at_close.get('components'))[0]]
    if updated['pt']=='B' and old['grades']['pt']!='B' and horizon==LABELS['week']:
        horizon=LABELS['fortnight']
    return {**old,'grades':updated,'research_horizon':horizon,'pt_review':trace}


def run(study,source,trial):
    dest=trial/'父结构独立退离与前置否决'
    markets=read(source/'读图行情.json');manifest=read(study/'manifest.json');profiles=read(study/'learned-events.json')
    root=trial/'整理中断与承接/原始行情分档回放'
    bundles={}
    for file in (trial/'前置修正组合回放').glob('*.joblib'):
        name=file.stem
        original=(joblib.load(file),joblib.load(trial/f'DL九十根单路回放/{name}.joblib'),
                  joblib.load(root/f'{name}.joblib'),joblib.load(trial/f'动能实体与回吐/{name}.joblib')['joint'])
        stop={k:joblib.load(trial/f'释放可评与止步/{name}-{k}.joblib') for k in ('facts','with_contour')}
        head=joblib.load(dest/f'{name}-折外选价及分级.joblib')
        bundles[name]=original,stop,head
    predictions={}
    for m in manifest:
        n=m['n'];bundle=bundles[profiles[str(n)]['profile']]
        assert m['cluster'] not in bundle[2]['train_sources'] and m['cluster'] not in bundle[0][0]['train_clusters']
        predictions[n]=infer(dict(dataset=markets[str(n)],sha256=m['sha']),*bundle)
    save(dest/'单路全库行情推理.json',predictions)
    # Only now open the reference labels and expected score deltas.
    prior={r['n']:r for r in read(trial/'释放可评与止步/前置断层同窗回放.json')['rows']}
    frozen={r['n']:r for r in read(dest/'三次上沿退离整库回放.json')['rows'] if r['arm']=='confirmed'}
    graded=read(study/'full-visits-cells.json')
    veto=read(trial/'按实段学习末端质量/前置否决的同窗审计.json')['rows']
    hard={r['n'] for r in read(trial/'完整性与分层.json')['cases'] if r['hard']}
    stats=defaultdict(Counter);extra=[];details=[]
    for m in manifest:
        n=m['n'];v=predictions[n];b=prior[n];ak=f"{v['bar']}_{v['direction']}"
        assert ak==b['auto']==frozen[n]['auto']
        _,stop,head=bundles[profiles[str(n)]['profile']]
        res={}
        for key,row in b['values'].items():
            at,side=key.split('_')
            g,trace=review(markets[str(n)],int(at),side,row['paired'],head,stop)
            previous=frozen[n]['grades'][key]
            assert previous['pt']==g['pt']
            if previous!=g: extra.append(dict(n=n,key=key,before=previous,after=g,trace=trace))
            res[key]=g
        assert v['grades']==res[ak]
        details.append(dict(n=n,auto=ak,values=res))
        for scope in ['all',m['split']]+(['hard'] if n in hard else []):
            z=stats[scope];pr=v['research_horizon'];y=m['group']
            z.update(charts=1,horizon=int(pr==y),false=int(y==LABELS['other']!=pr),miss=int(pr==LABELS['other']!=y))
            for c in graded:
                if c['n']!=n:continue
                k=f"{c['at']}_{c['side']}";hit=res[k][c['dim']]==c['reference']
                z.update(cells=1,hit=int(hit),strict=int(hit and k==ak))
                if c['dim']=='pt':z['PT_'+c['reference']]+=hit
            for v0 in veto:
                if v0['n']==n:z.update(slots=len(v0['blocked']),over=sum(res[v0['key']][d] in RATED for d in v0['blocked']))
    assert (stats['all']['charts'],stats['all']['cells'],stats['all']['slots'])==(182,601,406)
    save(dest/'单路及给定入口计分.json',dict(stats=stats,additional_stops=extra,details=details))
    print(dict(stats),len(extra))


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for n in ('study','source','trial'):p.add_argument(n,type=Path)
    args=p.parse_args()
    run(**vars(args))
