"""One isolated locator-ranking experiment with fixed proposals and features."""
import argparse
from collections import Counter, defaultdict
from pathlib import Path
import sys
import joblib
import numpy as np
from sklearn.ensemble import HistGradientBoostingClassifier
from .audit import read, save
from .contracts import digest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from v3_event_locator import proposals


def choose(model, values, prior_scores):
    shortlist=np.argsort(-prior_scores,kind='stable')[:5]
    if len(shortlist)==1:return int(shortlist[0]),[1.]
    pairs=[(i,j) for i in shortlist for j in shortlist if i!=j]
    probabilities=model.predict_proba(np.asarray([values[i]-values[j] for i,j in pairs]))[:,1]
    wins={int(i):[] for i in shortlist}
    for (i,j),p in zip(pairs,probabilities):wins[int(i)].append(float(p))
    scores=[float(np.mean(wins[int(i)])) for i in shortlist]
    return int(shortlist[int(np.argmax(scores))]),scores


def run(study, source, out):
    out.mkdir(parents=True,exist_ok=True)
    if not (out/'spec.json').exists():raise ValueError('Freeze experiment spec before running')
    trial=study/'V5/连续性核验'
    meta=read(study/'manifest.json');by={m['n']:m for m in meta}
    markets=read(source/'读图行情.json');profiles=read(study/'learned-events.json')
    refs={r['n']:r for r in (read(p) for p in (study/'entries').glob('*.json'))}
    cached=read(out.parent/'locator_market_receipts.json')
    observations={}
    for m in meta:
        n=m['n'];ds=markets[str(n)];assert digest(ds)==m['sha']
        coords,X=proposals(ds);observations[n]=(coords,X)
    predictions={};training={}
    for path in sorted((trial/'前置修正组合回放').glob('*.joblib')):
        profile=path.stem;bundle=joblib.load(path);allowed=set(bundle['train_clusters'])
        xx=[];yy=[];ww=[];train_cases=[]
        for n,r in refs.items():
            if r['cluster'] not in allowed:continue
            assert by[n]['split']=='development'
            coords,X=observations[n]
            found=[i for i,c in enumerate(coords) if c[:2]==(r['endpoint'],r['side'])]
            if not found:continue
            assert len(found)==1
            good=found[0];negative=[i for i in range(len(coords)) if i!=good]
            for i in negative:
                delta=X[good]-X[i]
                xx.extend([delta,-delta]);yy.extend([True,False]);ww.extend([1/len(negative)]*2)
            train_cases.append(n)
        model=HistGradientBoostingClassifier(max_iter=65,max_leaf_nodes=7,min_samples_leaf=18,
            l2_regularization=1,random_state=711,early_stopping=False).fit(xx,yy,sample_weight=ww)
        joblib.dump(dict(model=model,train_clusters=sorted(allowed),training_cases=train_cases,
                         spec_sha=digest(read(out/'spec.json'))),out/f'{profile}.joblib')
        training[profile]=dict(cases=len(train_cases),pairs=len(xx),clusters=len({by[n]['cluster'] for n in train_cases}))
        for m in meta:
            n=m['n']
            if profiles[str(n)]['profile']!=profile:continue
            assert m['cluster'] not in allowed
            coords,X=observations[n];scores=bundle['locator'].predict_proba(X)[:,1]
            old=int(np.argmax(scores));new,wins=choose(model,X,scores)
            assert list(coords[old][:2])==[cached[str(n)]['ranking'][0][k] for k in ('at','side')]
            predictions[str(n)]=dict(bar=coords[new][0],direction=coords[new][1],old=list(coords[old][:2]),
                profile=profile,source_sha=m['sha'],top5=[list(coords[i][:2]) for i in np.argsort(-scores,kind='stable')[:5]],wins=wins)
    save(out/'market_predictions.json',predictions)
    cells=read(study/'full-visits-cells.json');by_cells=defaultdict(list)
    for c in cells:by_cells[c['n']].append(c)
    stats=defaultdict(Counter);rows=[]
    for m in meta:
        n=m['n'];p=predictions[str(n)];cs=by_cells[n];dl=next(c for c in cs if c['dim']=='dl')
        new=(p['bar'],p['direction']);old=tuple(p['old']);expected=(dl['at'],dl['side'])
        x=old==expected;y=new==expected;single=len({(c['at'],c['side']) for c in cs})==1
        for scope in ('all',m['split']):
            z=stats[scope];z.update(cases=1,old_dl=x,new_dl=y,gain=y and not x,loss=x and not y,
                old_all_clocks=single and x,new_all_clocks=single and y,
                old_cells=sum((c['at'],c['side'])==old for c in cs),
                new_cells=sum((c['at'],c['side'])==new for c in cs),changed=new!=old)
        if new!=old:rows.append(dict(n=n,symbol=m['symbol'],split=m['split'],old=list(old),new=list(new),
                                    reference=list(expected),old_hit=x,new_hit=y))
    save(out/'score.json',dict(stats=stats,training=training,changes=rows))
    print(dict(stats),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('study','source','out'):p.add_argument(arg,type=Path)
    run(**vars(p.parse_args()))
