"""Frozen2x2 PT candidate pool by confidence policy, no fitted-head changes."""
import argparse
from collections import Counter,defaultdict
from pathlib import Path
from unittest.mock import patch
from contextlib import nullcontext
from .audit import read,save
from .contracts import digest,score_case
from .research_runtime import load,predict
from .pt_pool import extend_options
from .pt_policy import review
import v5_bound_excursion_replay as boundary
import v5_witness_market_replay as witness


def run(study,source,out):
    dest=out/'PT候选与回退2x2';spec=read(dest/'spec.json');trial=study/'V5/连续性核验'
    market=read(source/'读图行情.json');meta=read(study/'manifest.json');profiles=read(study/'learned-events.json')
    cells=read(study/'full-visits-cells.json');previous={r['n']:r for r in read(trial/'释放可评与止步/前置断层同窗回放.json')['rows']}
    models={n:load(study,n) for n in sorted({r['profile'] for r in profiles.values()})}
    active=read(out/'active_research_control.json');controls={False:read(Path(active['predictions'])),True:read(out/'PT保留非最多反应组/automatic_predictions.json')}
    given=read(out/'current_context_grade_receipts.json')['values'];expanded_given={r['n']:r for r in read(out/'PT保留非最多反应组/given_pt_score.json')['rows']}
    frozen_review=witness.review;results={};control_checks={}
    for expanded in (False,True):
        arm=dest/('expanded_direct' if expanded else 'original_direct');arm.mkdir(exist_ok=True)
        baseline=controls[expanded];memo={};trace={};checks=Counter()
        def calculate(n,key,initial,threshold):
            token=n,key,threshold
            if token not in memo:
                at,side=key.split('_');b=models[profiles[str(n)]['profile']]
                memo[token]=review(market[str(n)],int(at),side,initial,b.pt,b.stop,threshold)
            return memo[token]
        with (patch.object(boundary,'options',extend_options) if expanded else nullcontext()):
            for m in meta:
                n=m['n'];b=baseline[str(n)];key=f"{b['bar']}_{b['direction']}";initial=previous[n]['values'][key]['paired'];model=models[profiles[str(n)]['profile']]
                control=calculate(n,key,initial,.75);expected=frozen_review(market[str(n)],b['bar'],b['direction'],initial,model.pt,model.stop)
                assert control==expected and control[0]==b['grades'],(expanded,n)
                checks['automatic_grades_and_trace_equivalent']+=1
            diag=defaultdict(Counter);reference_rows=[]
            for c in cells:
                if c['dim']!='pt':continue
                n=c['n'];key=f"{c['at']}_{c['side']}";initial=previous[n]['values'][key]['paired']
                old=calculate(n,key,initial,.75)[0]['pt'];new=calculate(n,key,initial,.5)[0]['pt']
                assert old==(expanded_given[n]['new'] if expanded else given[str(n)][key]['pt'])
                x=old==c['reference'];y=new==c['reference'];scope=next(m['split'] for m in meta if m['n']==n)
                for label in ('all',scope):diag[label].update(total=1,old_correct=x,new_correct=y,gain=y and not x,loss=x and not y)
                reference_rows.append(dict(n=n,old=old,new=new,reference=c['reference']))
            save(arm/'given_pt_score.json',dict(stats=diag,rows=reference_rows));print('given',expanded,dict(diag),flush=True)
            path=arm/'partial_automatic_predictions.json';pred=read(path) if path.exists() else {};sentinel=bool(pred)
            def direct(ds,at,side,grades,head,stop_heads):return review(ds,at,side,grades,head,stop_heads,.5)
            for m in meta:
                n=m['n'];b=baseline[str(n)];key=f"{b['bar']}_{b['direction']}";initial=previous[n]['values'][key]['paired']
                if str(n) in pred:continue
                model=models[profiles[str(n)]['profile']];assert m['cluster'] not in model.pt['train_sources'] and digest(market[str(n)])==m['sha']
                old,oldtrace=calculate(n,key,initial,.75);new,newtrace=calculate(n,key,initial,.5)
                changed=old!=new;check=not changed and not sentinel
                if changed or check:
                    with patch.object(witness,'review',direct):r=predict(dict(dataset=market[str(n)],sha256=m['sha']),model)
                    assert (r['bar'],r['direction'])==(b['bar'],b['direction']) and r['grades']==new
                    if check:
                        assert r['research_horizon']==b['group'];sentinel=True
                    pred[str(n)]=dict(bar=r['bar'],direction=r['direction'],grades=r['grades'],group=r['research_horizon'],replayed=True)
                else:pred[str(n)]={**b,'replayed':False}
                trace[str(n)]=dict(old=oldtrace,new=newtrace,changed=changed)
                save(path,pred)
                if len(pred)%40==0:print('processed',expanded,len(pred),flush=True)
        save(arm/'automatic_predictions.json',pred);save(arm/'decision_trace.json',trace);results[expanded]=pred
        totals=defaultdict(Counter);changes=[]
        for m in meta:
            n=m['n'];cs=[c for c in cells if c['n']==n];b=baseline[str(n)];a=pred[str(n)];x=score_case(b,cs);y=score_case(a,cs)
            for scope in ('all',m['split']):totals[scope].update(cases=1,cells=len(cs),old_exact=x['exact'],new_exact=y['exact'],old_flat=x['correct'],new_flat=y['correct'],old_group=b['group']==m['group'],new_group=a['group']==m['group'],gain=y['exact'] and not x['exact'],loss=x['exact'] and not y['exact'],reused=not a['replayed'])
            if (a['grades'],a['group'])!=(b['grades'],b['group']):changes.append(dict(n=n,split=m['split'],old=b,new=a,old_exact=x['exact'],new_exact=y['exact']))
        save(arm/'automatic_score.json',dict(stats=totals,changes=changes));control_checks[str(expanded)]=checks;print('automatic',expanded,dict(totals),flush=True)
    # Each arm is also measured against the accepted research control.
    summary={}
    for label,pred in [('original75',controls[False]),('expanded75',controls[True]),('original50',results[False]),('expanded50',results[True])]:
        stats=defaultdict(Counter)
        for m in meta:
            n=m['n'];cs=[c for c in cells if c['n']==n];a=pred[str(n)];b=controls[False][str(n)];x=score_case(b,cs);y=score_case(a,cs)
            for scope in ('all',m['split']):stats[scope].update(cases=1,cells=len(cs),exact=y['exact'],flat=y['correct'],group=a['group']==m['group'],gain=y['exact'] and not x['exact'],loss=x['exact'] and not y['exact'])
        summary[label]=stats
    save(dest/'summary.json',dict(arms=summary,control_reproductions=control_checks,spec_sha=digest(spec),scope='Frozen2x2 including accepted original75 and earlier expanded75; report all, no tuning from validation.'))
    print('summary',summary,flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('study','source','out'):p.add_argument(arg,type=Path)
    run(**vars(p.parse_args()))
