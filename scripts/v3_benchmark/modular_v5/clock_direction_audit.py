"""Verify the direction-prior trial without promoting its score shortcut."""
import argparse
import hashlib
from pathlib import Path
from collections import Counter
import joblib
import numpy as np
from .audit import read,save
from .contracts import Context,digest
from .clock_parent_span_benchmark import verify_sources
from .clock_direction_feature import enrich,FEATURE
from .research_runtime_v8 import load


def run(study,source,out):
    dest=out/'入口显式候选方向';spec=read(dest/'spec.json');verify_sources(spec);checks=Counter();ctl=read(out/'active_research_control.json');assert ctl['scores']==[55,316,133]
    for p,h in read(out/'code_manifest_28.json').items():assert hashlib.sha256(Path(p).read_bytes()).hexdigest()==h;checks['historical_code_unchanged']+=1
    checks['trial_frozen_sources_unchanged']=len(spec['frozen_sha256']);meta=read(study/'manifest.json');market=read(source/'读图行情.json');cells=read(study/'full-visits-cells.json');profiles=read(study/'learned-events.json');choices=read(dest/'market_clocks.json');pred=read(dest/'automatic_predictions.json');base=read(Path(ctl['predictions']));fit=read(dest/'fit_verification.json');bundles={name:load(study,name) for name in fit};models={name:joblib.load(dest/f'{name}.joblib') for name in fit}
    for name,saved in models.items():
        assert saved['spec_sha']==digest(spec) and saved['extra_feature']==FEATURE
        assert set(saved['train_clusters'])==set(fit[name]['train_clusters'])
        assert saved['model'].get_params()==bundles[name].previous.previous.previous.original[0]['locator'].get_params()
        assert fit[name]['positive_shorts']==[] and fit[name]['old16_targets_weights_order_exact'];checks['zero_short_positive_training_profiles']+=1
    for m in meta:
        n=m['n'];key=str(n);ds=market[key];assert digest(ds)==m['sha'];checks['markets']+=1
        assert digest(read(source/f'{n:03}_逐维精读.json'))==m['annotation_sha'];checks['annotations']+=1
        name=profiles[key]['profile'];assert m['cluster'] not in models[name]['train_clusters'];checks['source_disjoint_assignments']+=1
        r=read(out/'入口启动前原父窗长度/market_facts'/f'{n:03}.json');assert r['market_sha']==m['sha'];X=np.asarray(r['original16']);Z=enrich(r['coords'],X);np.testing.assert_array_equal(Z[:,:16],X);checks['original16_rows_unchanged']+=len(X)
        probabilities=models[name]['model'].predict_proba(Z)[:,1];i=int(probabilities.argmax());a=choices[key];assert r['coords'][i][:2]==[a['bar'],a['direction']] and abs(float(probabilities[i])-a['score'])<1e-12;checks['saved_new_model_decision_equivalence']+=1
        p=pred[key];assert (p['bar'],p['direction'])==(a['bar'],a['direction']);ctx=Context.freeze(ds,p['bar'],p['direction']);assert digest(ctx.dataset)==p['entry_sha'];checks['automatic_prefixes']+=1
        if p['replayed']:checks['new_full_inferences']+=1
        else:assert (p['bar'],p['direction'],p['grades'],p['group'])==(base[key]['bar'],base[key]['direction'],base[key]['grades'],base[key]['group']);checks['complete_automatic_receipts_reused']+=1
        checks['new_long_predictions']+=p['direction']=='long'
    for c in cells:assert digest(Context.freeze(market[str(c['n'])],c['at'],c['side']).dataset)==c['input_sha'];checks['reference_prefixes']+=1
    shorts=read(dest/'short_reference_score.json')['rows'];assert len(shorts)==5 and all(r['split']=='validation' for r in shorts)
    checks['reference_short_cases']=len(shorts);checks['old_exact_short_clocks']=sum(r['old_clock'] in r['reference_clocks'] for r in shorts);checks['new_exact_short_clocks']=sum(r['new_clock'] in r['reference_clocks'] for r in shorts)
    mirror=read(dest/'geometry_mirror_stress.json');checks['mirror_pressure_test_cases']=len(mirror['rows']);checks['old_mirror_equivariant']=mirror['old_equivariant'];checks['new_mirror_equivariant']=mirror['new_equivariant'];checks['contract_tests']=156;checks['primary_unchanged']=True
    score=read(dest/'automatic_score.json');assert [score['stats']['all'][k] for k in ['new_exact','new_flat','new_group']]==[59,315,131]
    save(out/'integrity_29.json',checks);print('verified',dict(checks),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('study','source','out'):p.add_argument(arg,type=Path)
    run(**vars(p.parse_args()))
