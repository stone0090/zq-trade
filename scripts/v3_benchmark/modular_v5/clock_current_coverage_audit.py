"""Audit current automatic clock coverage/rank using sealed market facts.

Seal all market-only selections before opening scored clocks. No refitting,
grade assembly or full replay; top-k/oracle counts are diagnostic bounds.
"""
import argparse,hashlib
from pathlib import Path
from collections import Counter,defaultdict
import numpy as np
from .audit import read,save
from .contracts import digest
from .research_runtime_v14 import load
from .clock_cohort_coverage import clock_layers
from .clock_measured_gate import choose
from .parent_evidence_clock_cache import CachedClockFacts


def run(study,source,out):
    dest=out/'当前定位覆盖与排序复核';spec=read(dest/'spec.json');sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
    for p,h in spec['frozen_sha256'].items():assert sha(p)==h,p
    profiles=read(study/'learned-events.json');market=read(source/'读图行情.json');meta=read(study/'manifest.json');cache=CachedClockFacts.from_files(out);bundles={n:load(study,n) for n in {p['profile'] for p in profiles.values()}};choices={}
    for m in meta:
        n=str(m['n']);ds=market[n];row=cache.rows[digest(ds)];coords=row['coords'];X=row['original16'];Z=cache.enrich(ds,coords,X);b11,b10,b9,b8,b7,b5,b4=clock_layers(bundles[profiles[n]['profile']].previous.previous);assert m['cluster'] not in b4.original[0]['train_clusters'];old=b4.original[0]['locator'].predict_proba(X);new=b10.clock_head.predict_proba(Z);gate=choose(old,new,Z[:,-1]);prob=new if gate['apply_augmented'] else old;order=np.argsort(-prob[:,1],kind='stable');assert int(order[0])==gate['index'];choices[n]=dict(market_sha=digest(ds),coords=coords,selected=coords[gate['index']][:2],gate=gate,order=order.tolist(),probabilities=prob[:,1].tolist())
    save(dest/'sealed_market_choices.json',choices)
    ctl=read(out/'active_research_control.json');base=read(Path(ctl['predictions']));cells=read(study/'full-visits-cells.json');stats=defaultdict(Counter);details=[]
    for m in meta:
        n=str(m['n']);a=choices[n];b=base[n];assert a['selected']==[b['bar'],b['direction']];cs=[c for c in cells if c['n']==m['n']];refs=sorted(set((c['at'],c['side']) for c in cs));coords=a['coords'];target=refs[0] if len(refs)==1 else None;index=next((i for i,c in enumerate(coords) if tuple(c[:2])==target),None) if target else None;rank=a['order'].index(index)+1 if index is not None else None;exact=all(a['selected']==[c['at'],c['side']] for c in cs);last=len(market[n]['bars'])-1
        if exact:reason='selected_exact_all_scored_clocks'
        elif target is None:reason='multiple_scored_clocks_cannot_all_match_one_entry'
        elif index is not None:reason='candidate_present_but_ranked_elsewhere'
        elif target[0]<max(96,last-100):reason='target_outside_current_last100_candidate_window'
        else:reason='target_removed_by_signed_close_advance_filter'
        for scope in ('all',m['split']):
            z=stats[scope];z.update(cases=1,selected_exact=exact,coherent_candidate_available=index is not None,top3=rank is not None and rank<=3,top5=rank is not None and rank<=5,top10=rank is not None and rank<=10);z[reason]+=1
        if not exact:details.append(dict(n=m['n'],symbol=m['symbol'],split=m['split'],references=refs,selected=a['selected'],reason=reason,target_rank=rank,target_is_last=target is not None and target[0]==last,selected_is_last=a['selected'][0]==last,selected_direction_differs_from_all_references=all(a['selected'][1]!=s for at,s in refs),target=a['coords'][index] if index is not None else None))
    assert stats['all']['selected_exact']==131
    save(dest/'audit.json',dict(stats=stats,wrong_cases=details,actual_full_replays=0,new_fits=0,new_price_measurements=0,scope='Current14 clock-only audit from15001 sealed market candidates. All50 validation exposed. Top-k and candidate availability are diagnostic potential, not automatic whole-case successes. Five/multiple-clock cases retained, not deleted.'))
    for p,h in spec['frozen_sha256'].items():assert sha(p)==h,p
    print('current clock coverage',dict(stats),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for n in ('study','source','out'):p.add_argument('--'+n,type=Path,required=True)
    run(**vars(p.parse_args()))
