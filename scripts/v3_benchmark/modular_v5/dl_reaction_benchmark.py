"""One factor: add current-band reaction facts to the frozen DL boundary guard."""
import argparse
from collections import Counter,defaultdict
from pathlib import Path
import joblib
import numpy as np
from sklearn.base import clone
from .audit import read,save
from .contracts import Context,digest,score_case
from .research_runtime import load,predict,ResearchBundle
from .dl_reaction import measure,FEATURES
from v5_ninetieth_bar import at_boundary
from v3_entry_events import measure_entry
from v3_event_locator import proposals


class ExtraFactsGuard:
    def __init__(self,model,extra):self.model,self.extra=model,extra
    def predict_proba(self,values):
        return self.model.predict_proba([list(x)+self.extra for x in values])


def run(study,source,out):
    dest=out/'DL同价带反应事实';spec=read(dest/'spec.json')
    meta=read(study/'manifest.json');by={m['n']:m for m in meta};market=read(source/'读图行情.json')
    cells=read(study/'full-visits-cells.json');samples=[c for c in cells if c['dim']=='dl']
    profiles=read(study/'learned-events.json');bundles={n:load(study,n) for n in sorted({r['profile'] for r in profiles.values()})}
    memo={};receipts={}
    def observe(ds,at,side):
        context=Context.freeze(ds,at,side);key=(digest(context.dataset),side)
        if key not in memo:
            bars=context.dataset['bars'];launch=at-int(measure_entry(bars,side)['proposal_bars'])+1
            old=at_boundary(bars,side)
            context=Context.freeze(ds,at,side,launch=launch);facts=measure(context,launch-1)
            memo[key]=old,facts.facts['vector'];receipts['/'.join(key)]=dict(status=facts.status,facts=facts.facts,spans=facts.spans)
        return memo[key]
    models={};fits={}
    for name,b in bundles.items():
        allowed=set(b.original[0]['train_clusters']);old=b.original[1]
        train=[c for c in samples if by[c['n']]['split']=='development' and by[c['n']]['cluster'] in allowed
               and observe(market[str(c['n'])],c['at'],c['side'])[0] is not None]
        X=[observe(market[str(c['n'])],c['at'],c['side'])[0] for c in train];y=[c['reference']=='C' for c in train]
        reproduced=clone(old).fit(X,y)
        for field in ('mean_','var_','scale_'):
            assert np.array_equal(getattr(old[0],field),getattr(reproduced[0],field)),(name,field)
        for field in ('coef_','intercept_','classes_'):
            assert np.array_equal(getattr(old[1],field),getattr(reproduced[1],field)),(name,field)
        extra=[observe(market[str(c['n'])],c['at'],c['side'])[1] for c in train]
        Z=[list(x)+z for x,z in zip(X,extra)];head=clone(old).fit(Z,y);models[name]=head
        joblib.dump(dict(model=head,train_clusters=sorted(allowed),spec_sha=digest(spec)),dest/f'{name}.joblib')
        fits[name]=dict(cases=len(train),classes=Counter(y),exact_control_scaler_and_coefficients=True,
                       old_train=int(sum(old.predict(X)==y)),new_train=int(sum(head.predict(Z)==y)))
    save(dest/'fit_verification.json',fits)
    control=read(out/'active_research_control.json');base=read(Path(control['predictions']));pred={};trace=[];sentinel=False
    for m in meta:
        n=m['n'];ds=market[str(n)];name=profiles[str(n)]['profile'];bundle=bundles[name]
        assert m['cluster'] not in bundle.original[0]['train_clusters']
        coords,values=proposals(ds);i=int(bundle.original[0]['locator'].predict_proba(values)[:,1].argmax())
        at,side=coords[i][:2];b=base[str(n)];assert (at,side)==(b['bar'],b['direction'])
        x,z=observe(ds,at,side);a=None if x is None else float(bundle.original[1].predict_proba([x])[0,1])
        q=None if x is None else float(models[name].predict_proba([list(x)+z])[0,1])
        same=(a is None or a<.75)==(q is None or q<.75);check=same and not sentinel
        if not same or check:
            old=bundle.original;guard=ExtraFactsGuard(models[name],z)
            modified=ResearchBundle((old[0],guard,*old[2:]),bundle.stop,bundle.pt,name,'dl-band-reactions-v1')
            r=predict(dict(dataset=ds,sha256=m['sha']),modified)
            assert (r['bar'],r['direction'])==(at,side)
            if check:
                assert (r['grades'],r['research_horizon'])==(b['grades'],b['group']);sentinel=True
            pred[str(n)]=dict(bar=at,direction=side,grades=r['grades'],group=r['research_horizon'],replayed=True)
        else:pred[str(n)]={**b,'replayed':False}
        trace.append(dict(n=n,at=at,side=side,old_probability=a,new_probability=q,threshold_changed=not same))
        if len(pred)%30==0:
            save(dest/'partial_automatic_predictions.json',pred);print('processed',len(pred),flush=True)
    save(dest/'automatic_predictions.json',pred);save(dest/'decision_trace.json',trace)
    stats=defaultdict(Counter);changes=[]
    for m in meta:
        n=m['n'];cs=[c for c in cells if c['n']==n];b=base[str(n)];a=pred[str(n)]
        x=score_case(b,cs);y=score_case(a,cs)
        for scope in ('all',m['split']):
            stats[scope].update(cases=1,cells=len(cs),old_exact=x['exact'],new_exact=y['exact'],old_flat=x['correct'],new_flat=y['correct'],
                old_group=b['group']==m['group'],new_group=a['group']==m['group'],gain=y['exact'] and not x['exact'],loss=x['exact'] and not y['exact'],reused=not a['replayed'])
        if (a['grades'],a['group'])!=(b['grades'],b['group']):changes.append(dict(n=n,split=m['split'],old=b,new=a,old_exact=x['exact'],new_exact=y['exact']))
    assert [stats['all'][k] for k in ('old_exact','old_flat','old_group')]==control['scores']
    save(dest/'automatic_score.json',dict(stats=stats,changes=changes));print(dict(stats),flush=True)
    # Independent given-clock DL diagnostic: the old pre-guard head and duration
    # cap are reconstructed from frozen market features, never from DL references.
    given=read(out/'current_context_grade_receipts.json')['values'];raw=read(out/'raw_head_baseline.json')['records']
    raw={(r['n'],r['at'],r['side']):r for r in raw};diag=defaultdict(Counter);rows=[]
    for c in samples:
        n=c['n'];at=c['at'];side=c['side'];name=profiles[str(n)]['profile'];b=bundles[name]
        x,z=observe(market[str(n)],at,side);record=raw[n,at,side]
        # The raw head omits the explicit duration cap; reconstruct it here.
        initial=record['grades']['dl'];cache=read(study/f'V5/features/{n:03}.json')['entries'][f'{at}_{side}']['x']
        if max(cache['shape_'+k] for k in ('v3_count','w32_count','w64_count','w96_count'))<90:initial='C'
        op=None if x is None or initial!='S' else float(b.original[1].predict_proba([x])[0,1])
        np_=None if x is None or initial!='S' else float(models[name].predict_proba([list(x)+z])[0,1])
        old='C' if op is not None and op>=.75 else initial;new='C' if np_ is not None and np_>=.75 else initial
        assert old==given[str(n)][f'{at}_{side}']['dl'],(n,old,given[str(n)][f'{at}_{side}']['dl'])
        # Keep provenance of this diagnostic separate from final current receipts.
        hit=old==c['reference'];now=new==c['reference']
        for scope in ('all',by[n]['split']):diag[scope].update(total=1,old_correct=hit,new_correct=now,gain=now and not hit,loss=hit and not now)
        rows.append(dict(n=n,old=old,new=new,reference=c['reference']))
    save(dest/'given_clock_dl_score.json',dict(stats=diag,rows=rows));save(dest/'geometry_market_receipts.json',receipts)
    print('given DL',dict(diag),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('study','source','out'):p.add_argument(arg,type=Path)
    run(**vars(p.parse_args()))
