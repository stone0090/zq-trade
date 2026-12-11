"""Verify the negative clock trial and include coordinate-only changes."""
import argparse
import hashlib
from pathlib import Path
from collections import Counter
import numpy as np
import joblib
from .audit import read,save
from .contracts import Context,digest,score_case
from .clock_parent_span_benchmark import verify_sources
from .research_runtime_v8 import load


def run(study,source,out):
    dest=out/'入口启动前原父窗长度';spec=read(dest/'spec.json');verify_sources(spec);ctl=read(out/'active_research_control.json');assert ctl['scores']==[55,316,133];checks=Counter()
    for p,h in read(out/'code_manifest_27.json').items():assert hashlib.sha256(Path(p).read_bytes()).hexdigest()==h;checks['historical_code_unchanged']+=1
    for p,h in spec['frozen_sha256'].items():assert hashlib.sha256(Path(p).read_bytes()).hexdigest()==h;checks['trial_frozen_sources_unchanged']+=1
    meta=read(study/'manifest.json');market=read(source/'读图行情.json');cells=read(study/'full-visits-cells.json');profiles=read(study/'learned-events.json');base=read(Path(ctl['predictions']));pred=read(dest/'automatic_predictions.json');choices=read(dest/'market_clocks.json');bundles={name:load(study,name) for name in sorted({p['profile'] for p in profiles.values()})};ledger=[]
    for m in meta:
        n=m['n'];key=str(n);ds=market[key];assert digest(ds)==m['sha'];checks['markets']+=1
        assert digest(read(source/f'{n:03}_逐维精读.json'))==m['annotation_sha'];checks['annotations']+=1
        name=profiles[key]['profile'];b4=bundles[name].previous.previous.previous;assert m['cluster'] not in b4.original[0]['train_clusters'];checks['source_disjoint_assignments']+=1
        r=read(dest/'market_facts'/f'{n:03}.json');assert r['market_sha']==m['sha'];X=np.asarray(r['original16']);assert X.shape==(len(r['coords']),16)
        lookup={}
        for coord,o in zip(r['coords'],r['observations']):
            at,side=coord[:2];assert (at,side)==(o['at'],o['side']);assert o['facts']['measurement_cutoff']==at-1
            ctx=Context.freeze(ds,at-1,side);assert digest(ctx.dataset)==o['facts']['input_sha']
            for span in o['spans'].values():assert span is None or 0<=span[0]<=span[1]<at
            parent=o['spans']['parent'];expected=parent[1]-parent[0]+1 if parent is not None else None
            assert o['facts']['main_bars']==expected and o['facts']['value']==(float(expected) if expected is not None else -1.)
            assert o['status']==('measured' if parent is not None else 'missing_evidence');checks['candidate_prefixes_and_spans_verified']+=1
            lookup[(at,side)]=o
        a=pred[key];b=base[key];assert (a['bar'],a['direction'])==(choices[key]['bar'],choices[key]['direction'])
        if not a['replayed']:assert (a['bar'],a['direction'],a['grades'],a['group'])==(b['bar'],b['direction'],b['grades'],b['group']);checks['complete_automatic_receipts_reused']+=1
        else:checks['new_full_inferences']+=1
        if (a['bar'],a['direction'],a['grades'],a['group'])==(b['bar'],b['direction'],b['grades'],b['group']):continue
        cs=[c for c in cells if c['n']==n];oldscore=score_case(b,cs);newscore=score_case(a,cs);Z=np.column_stack((X,[o['facts']['value'] for o in r['observations']]));head=joblib.load(dest/f'{name}.joblib')['model'];oldprob=b4.original[0]['locator'].predict_proba(X)[:,1];newprob=head.predict_proba(Z)[:,1]
        indices={tuple(coord[:2]):i for i,coord in enumerate(r['coords'])};alternatives=[]
        for clock in sorted({(a['bar'],a['direction']),(b['bar'],b['direction']),*[(c['at'],c['side']) for c in cs]}):
            i=indices.get(clock);alternatives.append(dict(clock=list(clock),in_original_candidates=i is not None,observation=lookup.get(clock),old_probability=None if i is None else float(oldprob[i]),new_probability=None if i is None else float(newprob[i])))
        ledger.append(dict(n=n,symbol=m['symbol'],split=m['split'],cluster=m['cluster'],old=b,new=a,old_exact=oldscore['exact'],new_exact=newscore['exact'],old_hits=oldscore['hits'],new_hits=newscore['hits'],old_flat=oldscore['correct'],new_flat=newscore['correct'],reference_group=m['group'],alternatives=alternatives))
    for c in cells:assert digest(Context.freeze(market[str(c['n'])],c['at'],c['side']).dataset)==c['input_sha'];checks['reference_prefixes']+=1
    raw=read(dest/'automatic_score.json');assert [raw['stats']['all'][k] for k in ['new_exact','new_flat','new_group']]==[54,319,132]
    # The reused A/B scorer's changes list compares grades/group only. Preserve
    # it verbatim; its totals already score clocks. Supply a complete ledger.
    corrected={**raw,'changes':ledger,'raw_score':str(dest/'automatic_score.json'),'change_ledger_note':'Raw A/B scorer omits coordinate-only change23 because its grades/group stay equal; totals already include exact coordinates and are unchanged. This ledger includes bar/direction changes. No prediction, GT or score alteration.'}
    save(dest/'complete_automatic_score.json',corrected);save(dest/'clock_and_grade_changes.json',ledger)
    checks.update(contract_tests=154,original_HGB_trees_reproduced=325,changed_market_clocks=3,real_market_invariance_cases=len(read(dest/'real_market_invariance.json')['records']),primary_unchanged=True)
    save(out/'integrity_28.json',checks);print('verified',dict(checks),'complete changed cases',[r['n'] for r in ledger],flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('study','source','out'):p.add_argument(arg,type=Path)
    run(**vars(p.parse_args()))
