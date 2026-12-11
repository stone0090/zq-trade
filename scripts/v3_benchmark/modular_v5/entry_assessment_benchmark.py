"""Refresh current given-clock diagnostics after exact old and auto controls."""
import argparse
from pathlib import Path
from collections import Counter,defaultdict
from .audit import read,save
from .contracts import Context,digest
from .entry_assessment import before_pt,assess
from .research_runtime_v4 import load


def run(study,source,out):
    dest=out/'当前逐维上下文';spec=read(dest/'spec.json');control=read(out/'active_research_control.json')
    assert control['variant']=='modular-pt-candidate-witness-v4'
    meta=read(study/'manifest.json');by={r['n']:r for r in meta};data=read(source/'读图行情.json')
    cells=read(study/'full-visits-cells.json');profiles=read(study/'learned-events.json')
    auto=read(Path(control['predictions']));old={r['n']:r for r in read(study/'V5/连续性核验/释放可评与止步/前置断层同窗回放.json')['rows']}
    models={n:load(study,n) for n in sorted({r['profile'] for r in profiles.values()})}
    queries=defaultdict(set)
    for c in cells:queries[c['n']].add((c['at'],c['side']))
    for n,r in auto.items():queries[int(n)].add((r['bar'],r['direction']))
    checkpoint=dest/'partial_receipts.json';records=read(checkpoint) if checkpoint.exists() else {};checks=Counter()
    for n in sorted(queries):
        name=profiles[str(n)]['profile'];bundle=models[name]
        assert by[n]['cluster'] not in bundle.original[0]['train_clusters'] and digest(data[str(n)])==by[n]['sha']
        for at,side in sorted(queries[n]):
            key=f'{at}_{side}';token=f'{n}/{key}'
            if token not in records:
                ctx=Context.freeze(data[str(n)],at,side)
                legacy=before_pt(ctx,bundle)
                assert legacy['pre_pt']==old[n]['values'][key]['paired'],(n,key,legacy['pre_pt'],old[n]['values'][key]['paired'])
                now=assess(ctx,bundle);now['old_pre_pt_exactly_reproduced']=True;records[token]=now
                save(checkpoint,records)
            checks['legacy_pre_pt_contexts']+=int(records[token]['old_pre_pt_exactly_reproduced'])
        if n%30==0:print('case',n,'contexts',len(records),flush=True)
    for n,r in auto.items():
        point=records[f"{n}/{r['bar']}_{r['direction']}"]
        assert point['grades']==r['grades'],n
        checks['automatic_grade_equivalence']+=1
    stats=defaultdict(Counter);dims=defaultdict(Counter);case_hits=defaultdict(list);raw_hits=defaultdict(list)
    for c in cells:
        r=records[f"{c['n']}/{c['at']}_{c['side']}"];assert r['input_sha']==c['input_sha']
        hit=r['grades'][c['dim']]==c['reference'];raw=r['raw_heads'][c['dim']]==c['reference'];case_hits[c['n']].append(hit);raw_hits[c['n']].append(raw)
        for scope in ('all',by[c['n']]['split']):stats[scope].update(cells=1,correct=hit,raw_correct=raw)
        dims[c['dim']].update(total=1,correct=hit,raw_correct=raw)
    for n,hits in case_hits.items():
        for scope in ('all',by[n]['split']):stats[scope].update(cases=1,exact=all(hits),raw_exact=all(raw_hits[n]))
    assert (checks['automatic_grade_equivalence'],stats['all']['cells'])==(182,601)
    save(dest/'receipts.json',dict(recipe=control['variant'],spec_sha=digest(spec),records=records,checks=checks,
        warning='Given-clock diagnostics only. No reference grades enter inferencing; labels are read by scorer after all receipts. No final-cutoff group from supplied historical point.'))
    save(dest/'score.json',dict(stats=stats,dimensions=dims,checks=checks,unscored_slots=491,scope='601 reference cells at their own cutoff/direction, not automatic whole-case acceptance'))
    print('diagnostic',dict(stats),'dimensions',dict(dims),'checks',checks,flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('study','source','out'):p.add_argument(arg,type=Path)
    run(**vars(p.parse_args()))
