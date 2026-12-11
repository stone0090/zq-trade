"""Fixed PT61 heads: legacy control versus one measurement-cutoff factor."""
import argparse
from pathlib import Path
from collections import Counter,defaultdict
from .audit import read,save
from .contracts import Context,digest
from .facts import plain
from .research_runtime_v8 import load
from .research_runtime_v3 import context_scope
from .pt_object_scope_runtime import review,predict
from .clock_parent_span_benchmark import verify_sources
from .lk_ab_market_retention import score


def run(study,source,out):
    dest=out/'PT对象完整启动前截止';spec=read(dest/'spec.json');verify_sources(spec);ctl=read(out/'active_research_control.json');assert ctl['scores']==[55,316,133]
    meta=read(study/'manifest.json');by={m['n']:m for m in meta};market=read(source/'读图行情.json');profiles=read(study/'learned-events.json');points=read(Path(ctl['context_receipts']))['records'];base=read(Path(ctl['predictions']));bundles={name:load(study,name) for name in sorted({p['profile'] for p in profiles.values()})};reviews={};checks=Counter()
    for mode in ['assessment_legacy','before_launch']:
        folder=dest/mode;path=folder/'partial_context_reviews.json';records=read(path) if path.exists() else {}
        for key,p in points.items():
            if key in records:continue
            n=int(key.split('/')[0]);b4=bundles[profiles[str(n)]['profile']].previous.previous.previous;assert by[n]['cluster'] not in b4.pt['train_sources'];ctx=Context.freeze(market[str(n)],p['at'],p['side']);assert digest(ctx.dataset)==p['input_sha']
            if p['side']=='short':r=dict(grades=p['grades'],trace=p['pt_review'],reused=True)
            else:
                with context_scope(b4):g,trace=review(ctx.dataset,ctx.at,ctx.side,p['pre_pt'],b4.pt,b4.stop,mode,True,'candidate',0)
                r=plain(dict(grades=g,trace=trace,reused=False))
                obj=r['trace'].get('PT_object')
                if obj and obj['status']=='measured':
                    assert obj['spans']['market_parent']==p['parent']
                    if mode=='before_launch':
                        assert obj['spans']['normalization_window'][1]<obj['facts']['launch_hypothesis']
                        assert obj['spans']['price_window'][1]<obj['facts']['launch_hypothesis']
            if mode=='assessment_legacy':
                assert r['grades']==p['grades'],key
                raw_trace={k:v for k,v in r['trace'].items() if k!='PT_object'};assert raw_trace==p['pt_review'],key
                checks['legacy_point_grade_and_policy_trace_exact']+=1
            records[key]=r;save(path,records)
            if len(records)%50==0:print('point',mode,len(records),flush=True)
        save(folder/'context_reviews.json',records);reviews[mode]=records
    # A new assembly-control sentinel verifies actual old-mode integration.
    control_path=dest/'assessment_legacy/full_sentinel.json'
    if not control_path.exists():
        m=next(m for m in meta if base[str(m['n'])]['direction']=='long');key=str(m['n']);r=predict(dict(dataset=market[key],sha256=m['sha']),bundles[profiles[key]['profile']],'assessment_legacy');b=base[key]
        assert (r['bar'],r['direction'],r['entry_sha'],r['grades'],r['research_horizon'])==(b['bar'],b['direction'],b['entry_sha'],b['grades'],b['group']);save(control_path,dict(n=m['n'],bar=r['bar'],direction=r['direction'],grades=r['grades'],group=r['research_horizon'],exact_control=True))
    folder=dest/'before_launch';cells=read(study/'full-visits-cells.json');given=defaultdict(Counter);rows=[];scopechecks=Counter()
    for key,p in reviews['before_launch'].items():
        old=reviews['assessment_legacy'][key]['trace'].get('PT_object');new=p['trace'].get('PT_object')
        if old and new and old['status']==new['status']=='measured':
            scopechecks.update(measured_objects=1,changed_first45=old['facts']['vector45']!=new['facts']['vector45'],changed_center=old['facts']['selected_center']!=new['facts']['selected_center'],changed_band=old['facts']['selected_band']!=new['facts']['selected_band'],changed_unit=old['facts']['unit']!=new['facts']['unit'],changed_price_window=old['spans']['price_window']!=new['spans']['price_window'])
    for c in cells:
        key=f"{c['n']}/{c['at']}_{c['side']}";old=points[key]['grades'][c['dim']];new=reviews['before_launch'][key]['grades'][c['dim']]
        for scope in ('all',by[c['n']]['split']):given[scope].update(cells=1,old_flat=old==c['reference'],new_flat=new==c['reference'])
        if old!=new:rows.append(dict(n=c['n'],dim=c['dim'],at=c['at'],side=c['side'],old=old,new=new,reference=c['reference']))
    save(folder/'given_context_score.json',dict(stats=given,changes=rows,scope='Supplied-clock diagnostics only; all reference fields are scorer-only.'));save(dest/'scope_checks.json',scopechecks);print('scope',dict(scopechecks),flush=True)
    path=folder/'partial_automatic_predictions.json';pred=read(path) if path.exists() else {};sentinel=any(p.get('unchanged_sentinel') for p in pred.values())
    for m in meta:
        key=str(m['n'])
        if key in pred:continue
        old=base[key];k=f"{key}/{old['bar']}_{old['direction']}";grades=reviews['before_launch'][k]['grades'];changed=grades!=old['grades'];check=not changed and old['direction']=='long' and not sentinel
        if not changed and not check:r={**old,'replayed':False,'reused_from':'recipe8_same_actual_PT_policy_assembly'}
        else:
            result=predict(dict(dataset=market[key],sha256=m['sha']),bundles[profiles[key]['profile']],'before_launch');assert (result['bar'],result['direction'],result['entry_sha'],result['grades'])==(old['bar'],old['direction'],old['entry_sha'],grades)
            if check:assert result['research_horizon']==old['group'];sentinel=True
            r=dict(bar=result['bar'],direction=result['direction'],grades=result['grades'],group=result['research_horizon'],entry_sha=result['entry_sha'],replayed=True,unchanged_sentinel=check,pt_review=result['pt_review']);print('full inference',m['n'],'changed',changed,flush=True)
        pred[key]=r;save(path,pred)
    save(folder/'automatic_predictions.json',pred);scores=score(meta,cells,base,pred);assert [scores['stats']['all'][k] for k in ['old_exact','old_flat','old_group']]==ctl['scores'];save(folder/'automatic_score.json',scores);checks.update(new_full_inferences=sum(r['replayed'] for r in pred.values()),complete_automatic_receipts_reused=sum(not r['replayed'] for r in pred.values()),old_mode_sentinel=1);save(dest/'checks.json',checks);verify_sources(spec);print('automatic',dict(scores['stats']),'checks',dict(checks),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('study','source','out'):p.add_argument(arg,type=Path)
    run(**vars(p.parse_args()))
