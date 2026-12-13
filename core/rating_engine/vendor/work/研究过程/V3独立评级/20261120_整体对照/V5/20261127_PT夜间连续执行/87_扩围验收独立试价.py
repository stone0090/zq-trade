"""Audit stored PT arms on sealed archival reaction groups, without modifying GT."""
from collections import Counter,defaultdict
from importlib.util import module_from_spec,spec_from_file_location
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parent


def load(name,path):
    spec=spec_from_file_location(name,ROOT/path)
    module=module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


old=load('historical_joint_check','80_PT价带与具名反应同时验收.py')
seal=load('sealed_archival_transcription','85_原注具名反应冻结.py')
bench=old.bench
handoff=old.handoff
from pt_window_handoff import measure
from pt_witness_receipt import certify

ARMS=('given_DL_exact_price','given_DL_selected_price','machine_DL_selected_price','machine_DL_shadow_handoff')


def trial(role):
    scope=handoff.trial.windows.trial.guard
    scope.load_split(role)
    cases,_=bench.configure(role)
    market_archive=handoff.archive/role
    nominations=bench.read(market_archive/'几何候选封存.json')
    path=seal.ROOT/role/'登记封存.json'
    additional=seal.load(path)
    locations={
        '输入封存.json':path.parent, '原注逐例登记.tsv':path.parent,
        '登记口径.md':seal.ROOT, '85_原注具名反应冻结.py':ROOT,
    }
    assert set(locations)==set(additional['files'])
    for name,wanted in additional['files'].items():
        assert seal.sha(locations[name]/name)==wanted
    transcribed={q['id']:q for q in additional['rows']}
    rows=[]
    totals=defaultdict(lambda:defaultdict(Counter))
    cohort_rows=set(transcribed)
    for raw,r in cases:
        established=[p for p in r['witness_sets'] if len(p)>=3]
        newly=transcribed.get(r['id'])
        if established:
            assert not newly
            provenance='previously_named'
        elif newly and newly['status']=='registered':
            established=newly['triplet_alternatives']
            provenance='archival_transcription'
        else:
            continue
        cohort_rows.discard(r['id'])
        view=raw['dataset']
        at,side=r['at'],r['side']
        ctx,_,_=bench.coordinate(raw,r,'reference_DL')
        ref_input=dict(market=view,at=at,direction=side,dl=dict(grade='S',span=r['parent']))
        formal_path=market_archive/(r['id']+'.json')
        assert bench.sha(formal_path)==nominations['files'][r['id']]
        formal=bench.read(formal_path)
        market=raw['published']
        coordinate_matches=(market['bar'],market['direction'],market['entry_sha'])==(at,side,r['prefix_sha'])
        one=next((q for q in formal['options'] if 'official' in q['families']),None)
        official_window=one['window'] if one else None
        p_input=dict(market=view,at=market['bar'],direction=market['direction'],
                     dl=dict(grade=market['grades']['dl'],span=official_window))
        result=measure(p_input)
        reference_price=old.prior.given_line(ctx,r['bands'][0],'actual_arrival')
        exact=dict(used_tests=reference_price,qualifies=len(reference_price)>=3,
                   nomination=dict(center=sum(r['bands'][0])/2))
        candidates=(exact,certify(ref_input),certify(p_input,result['original_pt']),certify(p_input,result['pt']))
        item=dict(id=r['id'],old_index=r['n'],cluster=raw['cluster'],source=provenance,
                  reference_band=r['bands'][0],direction=side,grade=r['grade'],
                  origin=r['origin'],witness_sets=established,outcomes={})
        for k,c in zip(ARMS,candidates,strict=True):
            aligned=coordinate_matches if k.startswith('machine') else True
            summary=old.compare(c,{**r,'witness_sets':established},aligned)
            qualified=bool(summary['eligible_receipt'])
            miss_reason=('time_or_side' if not aligned else 'no_confirmed_line' if not qualified else
                         'wrong_price' if not summary['positive_price'] else
                         'wrong_episodes' if not summary['disjoint_named'] else 'joint_hit')
            item['outcomes'][k]=dict(reason=miss_reason,**summary)
            for group in ('all',provenance,side,r['grade'],r['origin']):
                totals[group][k].update([miss_reason,'n'])
        rows.append(item)
    assert cohort_rows=={p['id'] for p in additional['rows'] if p['status']=='excluded'}
    proof=dict(role=role,reference_original=bench.sha(bench.REFERENCE_SEAL),notes=seal.sha(path),
               nomination_seal=bench.sha(market_archive/'几何候选封存.json'),code=seal.sha(Path(__file__)),
               members=len(rows),metrics=totals,rows=rows)
    out=bench.FORENSICS/(role+'-原注具名反应扩围验收.json')
    bench.save_once(out,proof)
    print(role,'n',len(rows),flush=True)
    for group in ('all','previously_named','archival_transcription'):
        for arm,counts in totals[group].items():
            print(group,arm,dict(counts),flush=True)


if __name__=='__main__':
    trial(sys.argv[1])
