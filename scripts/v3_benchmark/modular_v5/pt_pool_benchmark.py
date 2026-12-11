"""One-factor PT candidate retention experiment with unchanged fitted heads."""
import argparse
from collections import Counter,defaultdict
from pathlib import Path
from unittest.mock import patch
import numpy as np
from .audit import read,save
from .contracts import Context,digest,score_case
from .research_runtime import load,predict
from .pt_pool import extend_options
from .facts import plain
import v5_bound_excursion_replay as boundary
from v5_pressure_pairs import contains_price
from v5_witness_market_replay import review


def run(study,source,out):
    dest=out/'PT保留非最多反应组';spec=read(dest/'spec.json');trial=study/'V5/连续性核验'
    meta=read(study/'manifest.json');by={m['n']:m for m in meta};market=read(source/'读图行情.json')
    profiles=read(study/'learned-events.json');models={n:load(study,n) for n in sorted({r['profile'] for r in profiles.values()})}
    oldaudit=read(out/'PT分层/candidate_audit_v2.json');parents={r['n']:r for r in read(trial/'开发父窗监督.json')}
    stats=defaultdict(Counter);rows=[];pair_cache={}
    def pairs(n,at,side,parent=None):
        key=n,at,side,tuple(parent) if parent else None
        if key not in pair_cache:
            ds=market[str(n)];old=boundary.prepare(ds,f'{at}_{side}',parent=parent,wick=True)
            with patch.object(boundary,'options',extend_options):
                new=boundary.prepare(ds,f'{at}_{side}',parent=parent,wick=True)
            assert bool(old)==bool(new)
            if old:
                assert old[1]==new[1] and digest(plain(old[0]))==digest(plain(new[0][:len(old[0])]))
            pair_cache[key]=old,new
        return pair_cache[key]
    for r in oldaudit['rows']:
        n=r['n'];p=parents[n];model=models[profiles[str(n)]['profile']]
        assert by[n]['split']=='development' and by[n]['cluster'] not in model.pt['train_sources']
        context=Context.freeze(market[str(n)],p['at'],p['side']);assert digest(context.dataset)==r['input_sha']
        row=dict(n=n,input_sha=r['input_sha'],reference_band=r['reference_band'],arms={})
        for arm,parent in [('machine_parent',None),('reference_parent',[p['start'],p['end']])]:
            old,new=pairs(n,p['at'],p['side'],parent)
            record={};highs={b['High'] for b in context.dataset['bars']}
            for label,pair in [('old',old),('new',new)]:
                opts,unit=pair;scores=model.pt['selector'].predict([v['x'] for v in opts]);winner=int(np.argsort(scores)[0]);minimum=int(np.argmin(scores))
                truth=[contains_price(v['center'],r['reference_band'],highs) for v in opts]
                record[label]=dict(count=len(opts),pool=any(truth),selected=bool(truth[winner]),center=float(opts[winner]['center']),coords=opts[winner]['coords'],
                    argmin_selected=bool(truth[minimum]),argmin_argsort_differ=winner!=minimum)
            a,b=record['old'],record['new'];assert (a['count'],a['pool'],a['argmin_selected'])==(r['arms'][arm]['candidate_count'],r['arms'][arm]['pool_contains'],r['arms'][arm]['selected'])
            stats[arm].update(total=1,old_pool=a['pool'],new_pool=b['pool'],old_selected=a['selected'],new_selected=b['selected'],
                gain=b['selected'] and not a['selected'],loss=a['selected'] and not b['selected'],old_candidates=a['count'],new_candidates=b['count'],
                legacy_tie_choice_difference=a['argmin_argsort_differ'])
            row['arms'][arm]=record
        rows.append(row)
    # This already-exposed validation case is a source-bound diagnostic only.
    ref=read(out/'PT外内层证据/175.json');n=ref['n'];old,new=pairs(n,ref['at'],ref['side']);selector=models[profiles[str(n)]['profile']].pt['selector'];aux={}
    highs={b['High'] for b in market[str(n)]['bars'][:ref['at']+1]}
    for label,pair in [('old',old),('new',new)]:
        opts,unit=pair;scores=selector.predict([v['x'] for v in opts]);i=int(np.argsort(scores)[0])
        aux[label]=dict(count=len(opts),pool=any(contains_price(v['center'],ref['band'],highs) for v in opts),center=opts[i]['center'],coords=opts[i]['coords'])
    save(dest/'candidate_score.json',dict(stats=stats,rows=rows,validation_auxiliary_175=aux,
        scope='65 development quoted-band cases.175 separate already-exposed validation auxiliary; no fitting and no independent-generalization claim. Runtime uses np.argsort as frozen evidence(); old audit argmin choice independently checked.'))
    print('objects',dict(stats),'MSTR',aux,flush=True)
    # Frozen pre-review grades permit reuse when this producer is unreachable.
    previous={r['n']:r for r in read(trial/'释放可评与止步/前置断层同窗回放.json')['rows']}
    control=read(out/'active_research_control.json');baseline=read(Path(control['predictions']))
    cells=read(study/'full-visits-cells.json');given=read(out/'current_context_grade_receipts.json')['values']
    diagnostics=defaultdict(Counter);given_rows=[]
    for c in cells:
        if c['dim']!='pt':continue
        n=c['n'];key=f"{c['at']}_{c['side']}";old=given[str(n)][key]['pt'];initial=previous[n]['values'][key]['paired']
        a,b=pairs(n,c['at'],c['side']);reachable=c['side']=='long' and initial['pt'] in ('A','B') and bool(a)
        if reachable and len(a[0])!=len(b[0]):
            model=models[profiles[str(n)]['profile']]
            with patch.object(boundary,'options',extend_options):
                new,_=review(market[str(n)],c['at'],c['side'],initial,model.pt,model.stop)
            letter=new['pt']
        else:letter=old
        x=old==c['reference'];y=letter==c['reference']
        for scope in ('all',by[n]['split']):diagnostics[scope].update(total=1,old_correct=x,new_correct=y,gain=y and not x,loss=x and not y)
        given_rows.append(dict(n=n,old=old,new=letter,reference=c['reference']))
    save(dest/'given_pt_score.json',dict(stats=diagnostics,rows=given_rows));print('givenPT',dict(diagnostics),flush=True)
    path=dest/'partial_automatic_predictions.json';pred=read(path) if path.exists() else {};sentinel=bool(pred);decisions=[]
    for m in meta:
        n=m['n'];b=baseline[str(n)];key=f"{b['bar']}_{b['direction']}";initial=previous[n]['values'][key]['paired']
        assert digest(market[str(n)])==m['sha']
        if str(n) in pred:continue
        model=models[profiles[str(n)]['profile']];assert m['cluster'] not in model.pt['train_sources']
        a,z=pairs(n,b['bar'],b['direction']);reachable=b['direction']=='long' and initial['pt'] in ('A','B') and bool(a)
        added=0 if not a else len(z[0])-len(a[0]);changed=reachable and added>0;check=not changed and not sentinel
        if changed or check:
            with patch.object(boundary,'options',extend_options):
                result=predict(dict(dataset=market[str(n)],sha256=m['sha']),model)
            assert (result['bar'],result['direction'])==(b['bar'],b['direction'])
            if check:
                assert (result['grades'],result['research_horizon'])==(b['grades'],b['group']);sentinel=True
            pred[str(n)]=dict(bar=result['bar'],direction=result['direction'],grades=result['grades'],group=result['research_horizon'],replayed=True)
        else:pred[str(n)]={**b,'replayed':False}
        decisions.append(dict(n=n,at=b['bar'],side=b['direction'],reachable=reachable,added_candidates=added,replayed=changed or check))
        save(path,pred)
        if len(pred)%30==0:print('processed',len(pred),flush=True)
    save(dest/'automatic_predictions.json',pred);save(dest/'replay_decisions.json',decisions)
    totals=defaultdict(Counter);changes=[]
    for m in meta:
        n=m['n'];cs=[c for c in cells if c['n']==n];b=baseline[str(n)];a=pred[str(n)];x=score_case(b,cs);y=score_case(a,cs)
        for scope in ('all',m['split']):
            totals[scope].update(cases=1,cells=len(cs),old_exact=x['exact'],new_exact=y['exact'],old_flat=x['correct'],new_flat=y['correct'],
                old_group=b['group']==m['group'],new_group=a['group']==m['group'],gain=y['exact'] and not x['exact'],loss=x['exact'] and not y['exact'],reused=not a['replayed'])
        if (b['grades'],b['group'])!=(a['grades'],a['group']):changes.append(dict(n=n,split=m['split'],old=b,new=a,old_exact=x['exact'],new_exact=y['exact']))
    assert [totals['all'][k] for k in ('old_exact','old_flat','old_group')]==control['scores']
    save(dest/'automatic_score.json',dict(stats=totals,changes=changes));print('automatic',dict(totals),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('study','source','out'):p.add_argument(arg,type=Path)
    run(**vars(p.parse_args()))
