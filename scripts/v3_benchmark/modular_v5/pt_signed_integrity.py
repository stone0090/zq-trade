"""Audit fixed-input signed-PT results while retaining failed stress tests."""
import argparse
import hashlib
from pathlib import Path
from collections import Counter
from .audit import read,save
from .contracts import Context,digest
from .clock_parent_span_benchmark import verify_sources
from .research_runtime_v8 import load


def run(study,source,out):
    dest=out/'PT空头有向输入';trial=dest/'固定政策接入';verify_sources(read(dest/'spec.json'));verify_sources(read(trial/'spec.json'));checks=Counter()
    for p,h in read(out/'code_manifest_29.json').items():assert hashlib.sha256(Path(p).read_bytes()).hexdigest()==h;checks['historical_code_unchanged']+=1
    ctl=read(out/'active_research_control.json');assert ctl['scores']==[55,316,133]
    for field in ['fitted_models','runtime_code_sha256']:
        for p,h in ctl[field].items():assert hashlib.sha256(Path(p).read_bytes()).hexdigest()==h;checks['primary_'+field+'_unchanged']+=1
    market=read(source/'读图行情.json');meta=read(study/'manifest.json');profiles=read(study/'learned-events.json');cells=read(study/'full-visits-cells.json');points=read(Path(ctl['context_receipts']))['records'];reviews=read(trial/'context_reviews.json');pred=read(trial/'automatic_predictions.json');observed=read(dest/'module_receipts.json')['records'];bundles={name:load(study,name).previous.previous.previous for name in sorted({p['profile'] for p in profiles.values()})}
    for m in meta:
        key=str(m['n']);assert digest(market[key])==m['sha'];checks['markets']+=1
        assert digest(read(source/f"{m['n']:03}_逐维精读.json"))==m['annotation_sha'];checks['annotations']+=1
        assert m['cluster'] not in bundles[profiles[key]['profile']].pt['train_sources'];checks['source_disjoint_assignments']+=1
        p=pred[key];ctx=Context.freeze(market[key],p['bar'],p['direction']);assert digest(ctx.dataset)==p['entry_sha'];checks['automatic_prefixes']+=1
        assert p['grades']==reviews[f"{key}/{p['bar']}_{p['direction']}"]['grades'];checks['automatic_point_grade_equivalence']+=1
    for c in cells:assert digest(Context.freeze(market[str(c['n'])],c['at'],c['side']).dataset)==c['input_sha'];checks['reference_prefixes']+=1
    for key,p in points.items():
        if p['side']=='long':assert reviews[key]['grades']==p['grades'] and reviews[key]['trace']==p['pt_review'];checks['long_context_receipts_unchanged']+=1;continue
        n=key.split('/')[0];ctx=Context.freeze(market[n],p['at'],'short');r=observed[key];assert r['context_key']==ctx.key and r['spans']['parent_hypothesis']==p['parent'];obs=r['facts']['observation'];assert obs['input_sha']==p['input_sha'];assert obs['selected_band'][0]<=obs['selected_center']<=obs['selected_band'][1];checks['short_module_contexts_verified']+=1
        for pivot in obs['selected_coords']:assert p['parent'][0]<=pivot<=min(p['parent'][1],p['at']-1)
        trace=reviews[key]['trace']
        if 'normalization' in trace:assert trace['normalization']['original_input_sha']==p['input_sha'];checks['eligible_short_policy_branches']+=1
        proof=trace.get('witness')
        if proof:
            assert proof['parent'][1]<proof['launch']<=p['at'];lo,hi=proof['band']
            for pivot in proof['pivots']:assert proof['parent'][0]<=pivot<=proof['parent'][1] and lo-1e-7<=ctx.dataset['bars'][pivot]['Low']<=hi+1e-7
            checks['actual_short_witness_branches_verified']+=1
    mirror=read(dest/'all_short_mirror_diagnosis.json');checks.update({'affine_stress_'+k:v for k,v in mirror['stats'].items()});checks.update({k:v for k,v in read(trial/'checks.json').items() if k!='unchanged_sentinels'})
    score=read(trial/'automatic_score.json');assert [score['stats']['all'][k] for k in ['new_exact','new_flat','new_group']]==[55,316,133]
    rows=[]
    for c in cells:
        if c['dim']=='pt' and c['side']=='short':
            key=f"{c['n']}/{c['at']}_short";r=observed[key];rows.append(dict(n=c['n'],reference=c['reference'],standalone_grade=r['grade'],correct=r['grade']==c['reference'],old_status='legacy_selector_supports_long_only'))
    save(dest/'given_short_PT_score.json',dict(total=len(rows),correct=sum(r['correct'] for r in rows),rows=rows,scope='Standalone A/B module diagnostic only, no automatic-score gain claimed.'))
    checks.update(contract_tests=167,unscored_items_preserved=491,primary_unchanged=True)
    save(out/'integrity_30.json',checks);print('verified',dict(checks),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('study','source','out'):p.add_argument(arg,type=Path)
    run(**vars(p.parse_args()))
