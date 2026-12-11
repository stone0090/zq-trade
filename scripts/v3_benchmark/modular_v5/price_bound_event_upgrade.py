"""Upgrade durable v1 facts to explicit contact, never rerun its counter."""
import argparse
from copy import deepcopy
from dataclasses import asdict
from pathlib import Path
from collections import Counter,defaultdict
from .audit import read,save
from .contracts import Context,digest
from .parent_count_fit import sha
from .price_bound_event_benchmark import DEST,ARMS
from .price_bound_events_v2 import upgrade


def run(study,source,out):
    dest=out/DEST;spec=read(dest/'contact_upgrade_spec.json');spec_sha=digest(spec)
    def verify():
        for p,h in spec['frozen_sha256'].items():assert sha(p)==h,p
    verify();oldspec=read(dest/'measurement_spec.json');assert read(dest/'measurement_complete.json')['spec_sha']==digest(oldspec);meta=read(study/'manifest.json');market=read(source/'读图行情.json');stats=defaultdict(Counter);new={};bodychecks=0
    for m in meta:
        n=str(m['n']);src=dest/'market_event_facts'/f'{m["n"]:03}.json';path=dest/'market_event_facts_v2'/src.name;old=read(src);assert old['spec_sha']==digest(oldspec) and old['market_sha']==digest(market[n])==m['sha']
        if path.exists():
            r=read(path);assert (r['spec_sha'],r['v1_receipt_sha'])==(spec_sha,sha(src));new[n]=r;continue
        r=deepcopy(old);r.update(spec_sha=spec_sha,v1_receipt_path=str(src),v1_receipt_sha=sha(src),scope='Explicit directional reach vs actual point range contact. Body/gap dates and bounded initial3body windows reused unchanged; no v1 counter rerun, no model or grade.')
        for point in r['records']:
            ctx=Context.freeze(market[n],point['at'],point['side']);assert digest(ctx.dataset)==point['input_sha']
            for arm in ARMS:
                before=deepcopy(point['answers'][arm]);after=asdict(upgrade(ctx,before));point['answers'][arm]=after
                assert len(before['facts']['hypotheses'])==len(after['facts']['hypotheses'])
                for a,b in zip(before['facts']['hypotheses'],after['facts']['hypotheses']):
                    assert a['object_id']==b['object_id']
                    for name,x in a['landmarks'].items():
                        y=b['landmarks'][name]
                        for k in ('body_span','bodies','gaps','body_sum_in_object_units','body_passages','gap_passages','first_body_passage','first_gap_open_beyond','within_first3','expired_first3'):assert x[k]==y[k]
                        assert x['first_touch']==y['first_directional_reach'] and x['age_from_first_touch']==y['age_from_first_directional_reach'];bodychecks+=1
        save(path,r);new[n]=r;print('contact upgrade',n,len(r['records']),flush=True)
    bodychecks=0
    for m in meta:
        r=new[str(m['n'])]
        for point in r['records']:
            for arm,answer in point['answers'].items():
                centers=[o['landmarks']['center'] for o in answer['facts']['hypotheses'] if 'center' in o['landmarks']];bodychecks+=3*len(centers)
                z=dict(points=1,with_objects=bool(answer['facts']['hypotheses']),with_actual_center_contact=any(v['first_range_contact'] is not None for v in centers),with_center_gap_without_contact_on_gap_candle=any(v['first_gap_open_beyond'] is not None and v['first_gap_open_beyond'] not in v['range_contacts'] for v in centers))
                for scope in ('all',m['split']):stats[arm+'/'+scope].update(z)
    coverage=read(dest/'reference_evidence_coverage.json')
    for detail in coverage['development_clock_errors']:
        key=detail['n'];at,side=detail['reference'];detail['points']=next(p for p in new[str(key)]['records'] if (p['at'],p['side'])==(at,side))
    for detail in coverage['focus']:
        if detail['point'] is not None:
            at,side=detail['point']['at'],detail['point']['side'];detail['point']=next(p for p in new[str(detail['n'])]['records'] if (p['at'],p['side'])==(at,side))
    coverage.update(scope='Scorer-only evidence coverage under explicit-range-contact v2. No new clock, grades, trade or teacher proof. All earlier first3 statistics use first DIRECTIONAL REACH, which may be a gap without actual contact.',contact_upgrade_spec_sha=spec_sha)
    save(dest/'reference_evidence_coverage_v2.json',coverage);verify();save(dest/'contact_upgrade_complete.json',dict(spec_sha=spec_sha,points_per_arm=15001,old_counter_replays=0,landmark_body_gap_window_preservation_checks=bodychecks,contact_stats=stats,new_models=0,new_grade_predictions=0,actual_full_replays=0,main_adopted=False,all_dependencies_exact=True));print('contact upgrade complete',dict(stats),'landmarks preserved',bodychecks,flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for n in ('study','source','out'):p.add_argument('--'+n,type=Path,required=True)
    run(**vars(p.parse_args()))
