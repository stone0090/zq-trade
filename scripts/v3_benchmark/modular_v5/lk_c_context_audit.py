"""Refresh recipe6 point receipts without treating supplied clocks as acceptance."""
import argparse
from pathlib import Path
from collections import Counter,defaultdict
from .audit import read,save
from .contracts import Context,digest
from .facts import plain
from .research_runtime_v6 import load,VERSION
from .lk_c_evidence import evaluate,should_veto
from .lk_c_runtime import candidate_scope
from .entry_assessment import assess


def run(study,source,out):
    ctl=read(out/'active_research_control.json');assert ctl['scores']==[51,312,128];old=read(Path(ctl['context_receipts']));market=read(source/'读图行情.json');profiles=read(study/'learned-events.json');meta=read(study/'manifest.json');bundles={n:load(study,n) for n in sorted({p['profile'] for p in profiles.values()})};inputs=read(out/'LK独立C否决输入盘点/current_context_inputs.json')['records'];dest=out/'LK独立C当前逐维上下文';path=dest/'partial_receipts.json';records=read(path) if path.exists() else {}
    for key,p in old['records'].items():
        if key in records:continue
        n=int(key.split('/')[0]);b=bundles[profiles[str(n)]['profile']];ctx=Context.freeze(market[str(n)],p['at'],p['side']);assert digest(ctx.dataset)==p['input_sha'];e=evaluate(inputs[key],b.C_model);veto=should_veto(p['initial_assembly'],e)
        if not veto:r={**p,'reused_from':'verified_recipe5_identical_score_entry_no_C_veto'}
        else:
            with candidate_scope(b.previous.lk_model,b.previous.lk_kernel,b.C_model):r=assess(ctx,b.previous.previous)
            assert (r['input_sha'],r['parent'],r['rear'])==(p['input_sha'],p['parent'],p['rear']);r['reused_from']=None
            for field in ['lk_candidate','raw_heads_role']:
                if field in p:r[field]=p[field]
        r.update(recipe=VERSION,lk_C_evidence={**e,'applied_to_primary_AB':veto},lk_C_observation=inputs[key]);records[key]=plain(r);save(path,records)
    predictions=read(out/'LK独立C浅层森林/automatic_predictions.json');choices=read(out/'LK独立C浅层森林/automatic_C_decisions.json');checks=Counter();accepted={}
    for m in meta:
        key=str(m['n']);a=predictions[key];point=records[f"{key}/{a['bar']}_{a['direction']}"];assert point['grades']==a['grades'];checks['automatic_grade_equivalence']+=1
        assert m['cluster'] not in bundles[profiles[key]['profile']].previous.previous.original[0]['train_clusters']
        accepted[key]=dict(bar=a['bar'],direction=a['direction'],grades=a['grades'],group=a['group'],entry_sha=point['input_sha'],lk_C_evidence=choices[key]['evidence'],assembly_provenance=dict(trial_receipt=str(out/'LK独立C浅层森林/automatic_predictions.json'),replayed_for_this_trial=a['replayed'],reused_from=a.get('reused_from')))
    # Preserve raw trial receipts; old model scores in reused execution metadata
    # are not relabelled as current RF scores. Current evidence is explicit above.
    save(out/'LK独立C浅层森林/accepted_automatic_predictions.json',accepted)
    cells=read(study/'full-visits-cells.json');stats=defaultdict(Counter);dims=defaultdict(Counter)
    for m in meta:
        cs=[c for c in cells if c['n']==m['n']];hits=[]
        for c in cs:
            r=records[f"{c['n']}/{c['at']}_{c['side']}"];assert r['input_sha']==c['input_sha'];correct=r['grades'][c['dim']]==c['reference'];hits.append(correct);dims[c['dim']].update(total=1,correct=correct)
        for scope in ('all',m['split']):stats[scope].update(cases=1,cells=len(cs),all_reference_points_correct=all(hits),flat_correct=sum(hits))
    checks.update(contexts=len(records),reused=sum(bool(r['reused_from']) for r in records.values()),new_context_assessments=sum(not bool(r['reused_from']) for r in records.values()))
    save(dest/'receipts.json',dict(recipe=VERSION,records=records,checks=checks,warning='Supplied-clock diagnostic only; C evidence and original compatibility raw heads are separate from actual assembly.'))
    save(dest/'given_context_score.json',dict(recipe=VERSION,stats=stats,dimensions=dims,checks=checks,scope='Diagnostic only, never substitutes for182 automatic acceptance',unscored_items=491));print(dict(stats),dict(checks),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('study','source','out'):p.add_argument(arg,type=Path)
    run(**vars(p.parse_args()))
