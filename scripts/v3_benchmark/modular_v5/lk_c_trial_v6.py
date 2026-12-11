"""Evaluate a replacement C head against recipe6, preserving the frozen A/B head."""
from pathlib import Path
from collections import Counter,defaultdict
from .audit import read,save
from .contracts import score_case
from .research_runtime_v6 import load,VERSION
from .lk_c_evidence import evaluate,should_veto
from .lk_c_runtime import predict


def run(study,source,out,dest,heads):
    ctl=read(out/'active_research_control.json');assert ctl['variant']==VERSION and ctl['scores']==[53,310,128]
    meta=read(study/'manifest.json');by={m['n']:m for m in meta};market=read(source/'读图行情.json');profiles=read(study/'learned-events.json');bundles={n:load(study,n) for n in heads};points=read(Path(ctl['context_receipts']))['records'];cells=read(study/'full-visits-cells.json');given=defaultdict(Counter);rows=[]
    for c in cells:
        if c['dim']!='lk':continue
        n=c['n'];name=profiles[str(n)]['profile'];assert by[n]['cluster'] not in bundles[name].previous.previous.original[0]['train_clusters'];p=points[f"{n}/{c['at']}_{c['side']}"];e=evaluate(p['lk_C_observation'],heads[name]);actual=c['reference']=='C';confirmed=e['confirmed_C'];ab=p['lk_candidate']['new_assembly_hook'];new='C' if should_veto({'lk':ab},e) else ab
        if p['grades']['dl']!='S':new=p['grades']['lk']
        old=p['grades']['lk']
        for scope in ('all',by[n]['split']):given[scope].update(cases=1,available=e['status']=='measured',C_reference=actual,C_confirmed=confirmed,true_C=actual and confirmed,false_C=not actual and confirmed,unconfirmed_C=actual and not confirmed,old_assembled_LK_correct=old==c['reference'],new_LK_candidate_correct=new==c['reference'])
        rows.append(dict(n=n,split=by[n]['split'],reference=c['reference'],evidence=e,AB_hook=ab,old=old,new=new))
    save(dest/'given_C_score.json',dict(stats=given,rows=rows,scope='Supplied-clock C evidence and conditional LK proposal only'));print(dest.name,'given',dict(given),flush=True)
    base=read(Path(ctl['predictions']));previous=read(Path(read(out/'research_control_lk_shallow_v5.json')['predictions']));choices={}
    for m in meta:
        n=m['n'];key=str(n);b=base[key];p=points[f"{n}/{b['bar']}_{b['direction']}"];e=evaluate(p['lk_C_observation'],heads[profiles[key]['profile']]);ab=p['lk_candidate']['new_assembly_hook'];choices[key]=dict(evidence=e,AB_hook=ab,veto=should_veto({'lk':ab},e),primary_veto=p['lk_C_evidence']['applied_to_primary_AB'])
    save(dest/'automatic_C_decisions.json',choices);print(dest.name,'sealed C vetoes',sum(c['veto'] for c in choices.values()),flush=True)
    alternatives=[]
    for folder in ['LK独立C否决固定验证','LK独立C经验先验对照']:
        alternatives.append((folder,read(out/folder/'automatic_predictions.json'),read(out/folder/'automatic_C_decisions.json')))
    path=dest/'partial_automatic_predictions.json';pred=read(path) if path.exists() else {};sentinel=any(r.get('unchanged_sentinel') for r in pred.values())
    for m in meta:
        n=m['n'];key=str(n)
        if key in pred:continue
        b=base[key];c=choices[key];known=None;reuse=None
        if c['veto']==c['primary_veto']:known=b;reuse='primary53_same_C_branch'
        elif not c['veto']:known=previous[key];reuse='frozen_recipe5_no_C_branch'
        else:
            for folder,values,decisions in alternatives:
                if decisions[key]['veto']:known=values[key];reuse=folder;break
        check=bool(reuse) and not sentinel
        if reuse and not check:pred[key]={**known,'replayed':False,'reused_from':reuse}
        else:
            name=profiles[key]['profile'];r=predict(dict(dataset=market[key],sha256=m['sha']),bundles[name].previous,heads[name]);assert (r['bar'],r['direction'])==(b['bar'],b['direction']);e=r['lk_C_input_calls'][0]['evidence'];assert e['confirmed_C']==c['evidence']['confirmed_C']
            if e['probability_C'] is not None:assert abs(e['probability_C']-c['evidence']['probability_C'])<1e-10
            if c['veto'] and r['grades']['dl']=='S':assert r['grades']['lk']=='C' and all(r['grades'][k]=='不适用' for k in ['sf','ty','dn'])
            if check:assert (r['grades'],r['research_horizon'])==(known['grades'],known['group']);sentinel=True
            pred[key]=dict(bar=r['bar'],direction=r['direction'],grades=r['grades'],group=r['research_horizon'],replayed=True,lk_C_input_calls=r['lk_C_input_calls'],unchanged_sentinel=check);print(dest.name,'full inference',n,'veto',c['veto'],flush=True)
        save(path,pred)
    save(dest/'automatic_predictions.json',pred);totals=defaultdict(Counter);changes=[];dims=defaultdict(Counter);groups=defaultdict(Counter)
    for m in meta:
        n=m['n'];key=str(n);cs=[c for c in cells if c['n']==n];b=base[key];a=pred[key];x=score_case(b,cs);y=score_case(a,cs)
        for scope in ('all',m['split']):totals[scope].update(cases=1,cells=len(cs),old_exact=x['exact'],new_exact=y['exact'],old_flat=x['correct'],new_flat=y['correct'],old_group=b['group']==m['group'],new_group=a['group']==m['group'],gain=y['exact'] and not x['exact'],loss=x['exact'] and not y['exact'],reused=not a['replayed'])
        for c in cs:dims[c['dim']].update(total=1,correct=(a['bar'],a['direction'],a['grades'][c['dim']])==(c['at'],c['side'],c['reference']))
        groups[m['group']].update(total=1,correct=a['group']==m['group'])
        if (b['grades'],b['group'])!=(a['grades'],a['group']):changes.append(dict(n=n,split=m['split'],cluster=m['cluster'],old=b,new=a,old_exact=x['exact'],new_exact=y['exact']))
    assert [totals['all'][k] for k in ('old_exact','old_flat','old_group')]==ctl['scores'];save(dest/'automatic_score.json',dict(stats=totals,dimensions=dims,groups=groups,changes=changes,unscored_items=491));print(dest.name,'automatic',dict(totals),flush=True)
