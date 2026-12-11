"""One-factor within-chart normalization of the frozen locator descriptors."""
import argparse
from collections import Counter,defaultdict
from pathlib import Path
import sys
import joblib
import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from .audit import read,save
from .contracts import digest,score_case
from .research_runtime import load,predict,ResearchBundle

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from v3_event_locator import proposals

RANK_COLUMNS=(2,3,6,7,10,12,13)


def enrich(coords,X):
    X=np.asarray(X)
    if X.ndim!=2 or X.shape[1]!=16 or len(coords)!=len(X):raise ValueError('Expected aligned frozen locator schema')
    if any(c[1] not in ('long','short') for c in coords) or not np.isfinite(X).all():
        raise ValueError('Explicit directions and finite market features required')
    extra=np.empty((len(X),len(RANK_COLUMNS)))
    for side in ('long','short'):
        indices=[i for i,c in enumerate(coords) if c[1]==side]
        for j,column in enumerate(RANK_COLUMNS):
            values=X[indices,column]
            extra[indices,j]=[(values<=v).mean() for v in values]
    return np.column_stack((X,extra))


class MarketClock:
    def __init__(self,original,probabilities):self.original=original;self.probabilities=probabilities
    def predict_proba(self,X):
        np.testing.assert_array_equal(X,self.original)
        return self.probabilities


def run(study,source,out):
    dest=out/'入口同图相对排名';spec=read(dest/'spec.json')
    meta=read(study/'manifest.json');by={m['n']:m for m in meta};data=read(source/'读图行情.json')
    profiles=read(study/'learned-events.json');refs={r['n']:r for r in (read(p) for p in (study/'entries').glob('*.json'))}
    control=read(out/'active_research_control.json');baseline=read(Path(control['predictions']))
    bundles={name:load(study,name) for name in sorted({r['profile'] for r in profiles.values()})}
    features={}
    for m in meta:
        n=m['n'];assert digest(data[str(n)])==m['sha']
        coords,X=proposals(data[str(n)]);features[n]=(coords,X,enrich(coords,X))
    heads={};pred={};training={}
    for name,bundle in bundles.items():
        groups=set(bundle.original[0]['train_clusters']);xx=[];yy=[];ww=[];train_cases=[]
        for n,r in refs.items():
            if r['cluster'] not in groups:continue
            assert by[n]['split']=='development'
            coords,old,X=features[n];y=np.asarray([(c[0],c[1])==(r['endpoint'],r['side']) for c in coords])
            if not y.any():continue
            xx.extend(X);yy.extend(y);ww.extend(np.where(y,1,1/max(1,sum(~y))));train_cases.append(n)
        head=HistGradientBoostingClassifier(max_iter=65,max_leaf_nodes=7,min_samples_leaf=18,
            l2_regularization=1,random_state=711,early_stopping=False).fit(xx,yy,sample_weight=ww)
        heads[name]=head;training[name]=dict(cases=len(train_cases),clusters=len({by[n]['cluster'] for n in train_cases}))
        joblib.dump(dict(model=head,train_clusters=sorted(groups),spec_sha=digest(spec)),dest/f'{name}.joblib')
        for m in meta:
            n=m['n']
            if profiles[str(n)]['profile']!=name:continue
            assert m['cluster'] not in groups
            coords,old,X=features[n];p=head.predict_proba(X);i=int(p[:,1].argmax())
            base_i=int(bundle.original[0]['locator'].predict_proba(old)[:,1].argmax())
            b=baseline[str(n)];assert coords[base_i][:2]==(b['bar'],b['direction'])
            pred[str(n)]=dict(bar=coords[i][0],direction=coords[i][1],profile=name,source_sha=m['sha'])
    save(dest/'market_predictions.json',pred)
    cells=read(study/'full-visits-cells.json');by_cells=defaultdict(list)
    for c in cells:by_cells[c['n']].append(c)
    stats=defaultdict(Counter);rows=[]
    for m in meta:
        n=m['n'];cs=by_cells[n];dl=next(c for c in cs if c['dim']=='dl');expected=(dl['at'],dl['side'])
        b=baseline[str(n)];a=pred[str(n)];old=(b['bar'],b['direction']);new=(a['bar'],a['direction']);x=old==expected;y=new==expected
        single=len({(c['at'],c['side']) for c in cs})==1
        for scope in ('all',m['split']):stats[scope].update(cases=1,old_dl=int(x),new_dl=int(y),gain=int(y and not x),loss=int(x and not y),
            old_all_clocks=int(single and x),new_all_clocks=int(single and y),changed=int(old!=new),
            old_cells=sum((c['at'],c['side'])==old for c in cs),new_cells=sum((c['at'],c['side'])==new for c in cs))
        if old!=new:rows.append(dict(n=n,symbol=m['symbol'],split=m['split'],old=list(old),new=list(new),reference=list(expected),old_hit=x,new_hit=y))
    proceed=stats['development']['new_dl']>stats['development']['old_dl'] and stats['validation']['new_dl']>=stats['validation']['old_dl']
    save(dest/'locator_score.json',dict(stats=stats,changes=rows,training=training,automatic_integration=proceed));print('locator',dict(stats),flush=True)
    if not proceed:return
    output={}
    for m in meta:
        n=m['n'];a=pred[str(n)];b=baseline[str(n)];name=a['profile']
        if (a['bar'],a['direction'])==(b['bar'],b['direction']):output[str(n)]={**b,'replayed':False}
        else:
            coords,old,X=features[n];prob=heads[name].predict_proba(X);bundle=bundles[name]
            altered={**bundle.original[0],'locator':MarketClock(old,prob)}
            wrapped=ResearchBundle((altered,*bundle.original[1:]),bundle.stop,bundle.pt,name,'locator-relative-trial')
            result=predict(dict(dataset=data[str(n)],sha256=m['sha']),wrapped)
            assert (result['bar'],result['direction'])==(a['bar'],a['direction'])
            output[str(n)]=dict(bar=result['bar'],direction=result['direction'],grades=result['grades'],group=result['research_horizon'],replayed=True)
        if len(output)%40==0:save(dest/'partial_automatic_predictions.json',output);print('processed',len(output),flush=True)
    save(dest/'automatic_predictions.json',output);totals=defaultdict(Counter);changes=[]
    for m in meta:
        n=m['n'];b=baseline[str(n)];a=output[str(n)];x=score_case(b,by_cells[n]);y=score_case(a,by_cells[n])
        for scope in ('all',m['split']):totals[scope].update(cases=1,cells=len(by_cells[n]),old_exact=int(x['exact']),new_exact=int(y['exact']),
            old_flat=x['correct'],new_flat=y['correct'],old_group=int(b['group']==m['group']),new_group=int(a['group']==m['group']),
            gain=int(y['exact'] and not x['exact']),loss=int(x['exact'] and not y['exact']),reused=int(not a['replayed']))
        if a['replayed']:changes.append(dict(n=n,split=m['split'],old=b,new=a,old_exact=x['exact'],new_exact=y['exact']))
    assert [totals['all'][k] for k in ('old_exact','old_flat','old_group')]==control['scores']
    save(dest/'automatic_score.json',dict(stats=totals,changes=changes));print(dict(totals),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('study','source','out'):p.add_argument(arg,type=Path)
    run(**vars(p.parse_args()))
