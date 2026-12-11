"""Evaluate another frozen joint-LK head, reusing identical completed branches."""
from pathlib import Path
from collections import Counter,defaultdict
from .audit import read,save
from .facts import plain
from .lk_joint_grade import evaluate
from .lk_joint_runtime import proposed_grade,point,predict
from .lk_ab_market_retention import score


def run(study,source,out,dest,bundles,models):
    ctl=read(out/'active_research_control.json');assert ctl['scores']==[62,330,135]
    meta=read(study/'manifest.json');by={m['n']:m for m in meta};cells=read(study/'full-visits-cells.json');profiles=read(study/'learned-events.json');market=read(source/'读图行情.json');points=read(Path(ctl['context_receipts']))['records'];base=read(Path(ctl['predictions']))
    previous=out/'LK十五事实联合分级';oldchoices=read(previous/'sealed_choices.json');oldcontrols=read(previous/'split_controls.json');assert oldcontrols['disabled_split_final_LK_exact']==241
    choices={}
    for key,p in points.items():
        c=oldchoices[key];assert c['input_sha']==p['input_sha'];proposal=evaluate(p['lk_AB15_observation'],models[profiles[key.split('/')[0]]['profile']]);old=proposed_grade(p['raw_heads']['lk'],c['AB'],c['C'],dict(grade=None));old='不适用' if p['grades']['dl']!='S' else old;assert old==p['grades']['lk']
        new=proposed_grade(p['raw_heads']['lk'],c['AB'],c['C'],proposal);new='不适用' if p['grades']['dl']!='S' else new
        choices[key]=dict(input_sha=p['input_sha'],old_split_LK=old,new_LK=new,same_LK=new==old,proposal=proposal,AB=c['AB'],C=c['C'])
    save(dest/'sealed_choices.json',choices);print('new LK changes',sum(not c['same_LK'] for c in choices.values()),flush=True)
    # The exact disabled-runtime control already completed under unchanged source/models/markets.
    save(dest/'disabled_actual_controls_reused.json',dict(source=str(previous/'disabled_actual_controls.json'),proof=read(previous/'disabled_actual_controls.json'),split_contexts_rechecked=241))
    priorpoints=read(previous/'context_receipts.json')['records'];priorpred=read(previous/'automatic_predictions.json');known=[('recipe14',points),('joint_shallow',priorpoints)];path=dest/'partial_contexts.json';reviews=read(path) if path.exists() else {}
    for key,p in points.items():
        if key in reviews:continue
        choice=choices[key];same=next(((origin,rs[key]) for origin,rs in known if rs[key]['grades']['lk']==choice['new_LK']),None)
        if same:r={**same[1],'reused_from':same[0]}
        else:
            n=key.split('/')[0];name=profiles[n]['profile'];r,f=point(market[n],p['at'],p['side'],bundles[name],models[name]);assert (r['input_sha'],r['parent'],r['rear'])==(p['input_sha'],p['parent'],p['rear']);assert r['grades']['lk']==choice['new_LK'] and r['grades']['dl']==p['grades']['dl'];assert plain(r['lk_AB15_observation'])==p['lk_AB15_observation'];assert r['lk_joint15_evidence']==choice['proposal']
            for field in ('PT_object_v9','measurement_roles','DL_bridge_qualification'):
                if field in p:r[field]=p[field]
            r['reused_from']=None;print('point depth',key,p['grades']['lk'],'->',r['grades']['lk'],flush=True)
        r['lk_joint15_evidence']=choice['proposal'];r['lk_evidence_roles']='Qualified joint letter or exact old split fallback; inherited compatibility raw heads are distinct.';reviews[key]=plain(r);save(path,reviews)
    save(dest/'context_receipts.json',dict(records=reviews,scope='Actual current14 assembly; identical effective-LK branches may reuse completed actual results. New joint probability metadata always replaced.'))
    path=dest/'partial_predictions.json';pred=read(path) if path.exists() else {};sentinel=any(p.get('unchanged_sentinel') for p in pred.values())
    for m in meta:
        n=str(m['n'])
        if n in pred:continue
        old=base[n];key=f"{n}/{old['bar']}_{old['direction']}";grades=reviews[key]['grades'];same=next(((origin,ps[n]) for origin,ps in [('recipe14',base),('joint_shallow',priorpred)] if ps[n]['grades']==grades),None);check=same is not None and not sentinel
        if same and not check:a={**same[1],'replayed':False,'reused_from':same[0]}
        else:
            name=profiles[n]['profile'];actual=predict(dict(dataset=market[n],sha256=m['sha']),bundles[name],models[name]);assert (actual['bar'],actual['direction'],actual['entry_sha'],actual['grades'])==(old['bar'],old['direction'],old['entry_sha'],grades)
            if check:assert actual['research_horizon']==same[1]['group'];sentinel=True
            a=dict(bar=actual['bar'],direction=actual['direction'],entry_sha=actual['entry_sha'],grades=grades,group=actual['research_horizon'],replayed=True,unchanged_sentinel=check);print('full depth',n,flush=True)
        pred[n]=a;save(path,pred)
    save(dest/'automatic_predictions.json',pred);scores=score(meta,cells,base,pred);save(dest/'automatic_score.json',scores);save(dest/'against_shallow_score.json',score(meta,cells,priorpred,pred));given=defaultdict(Counter);raw=defaultdict(Counter);rows=[]
    for m in meta:
        hits=[reviews[f"{c['n']}/{c['at']}_{c['side']}"]['grades'][c['dim']]==c['reference'] for c in cells if c['n']==m['n']]
        for scope in ('all',m['split']):given[scope].update(cases=1,cells=len(hits),exact=all(hits),flat=sum(hits))
    for c in cells:
        if c['dim']!='lk':continue
        p=choices[f"{c['n']}/{c['at']}_{c['side']}"]['proposal'];letter=p['classes'][p['probabilities'].index(max(p['probabilities']))] if p['probabilities'] else None
        for scope in ('all',by[c['n']]['split']):raw[scope].update(total=1,qualified=p['grade'] is not None,qualified_correct=p['grade']==c['reference'],argmax_correct=letter==c['reference'],unsupported_reference_class=c['reference'] not in p.get('classes',[]))
        rows.append(dict(n=c['n'],reference=c['reference'],proposal=p,argmax_letter=letter))
    save(dest/'given_context_score.json',dict(stats=given));save(dest/'independent_LK128_score.json',dict(stats=raw,rows=rows,scope='Raw independent supplied-clock diagnostics; unqualified/missing remain in128 denominator. Not automatic acceptance.'))
    print('depth score',scores['stats'],flush=True);print('depth independent',dict(raw),flush=True)
