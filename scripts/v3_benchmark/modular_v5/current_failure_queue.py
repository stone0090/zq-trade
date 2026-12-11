"""Scorer-only queue from sealed automatic and supplied-clock receipts."""
import argparse
from pathlib import Path
from collections import Counter
from .audit import read,save
from .contracts import DIMS,score_case


def run(study,out,destination):
    ctl=read(out/'active_research_control.json');meta=read(study/'manifest.json');cells=read(study/'full-visits-cells.json');pred=read(Path(ctl['predictions']));points=read(Path(ctl['context_receipts']))['records'];stats=Counter();first=Counter();sole=Counter();given_first=Counter();labels={d:Counter(c['reference'] for c in cells if c['dim']==d) for d in DIMS};rows=[]
    for m in meta:
        n=m['n'];cs=[c for c in cells if c['n']==n];a=pred[str(n)];scored=score_case(a,cs);clocks={(c['at'],c['side']) for c in cs};aligned=all((a['bar'],a['direction'])==clock for clock in clocks)
        wrong=[d for d in DIMS if d in scored['hits'] and not scored['hits'][d]];given_wrong=[]
        for c in cs:
            r=points[f"{n}/{c['at']}_{c['side']}"];assert r['input_sha']==c['input_sha']
            if r['grades'][c['dim']]!=c['reference']:given_wrong.append(c['dim'])
        given_wrong=[d for d in DIMS if d in given_wrong]
        stats.update(cases=1,auto_exact=scored['exact'],auto_flat=scored['correct'],auto_group=a['group']==m['group'],all_clocks_aligned=aligned,given_all_correct=not given_wrong,given_correct_but_clock_wrong=not given_wrong and not aligned,mixed_reference_clocks=len(clocks)>1)
        if not aligned:first['clock_or_direction']+=1
        elif wrong:
            first[wrong[0]]+=1
            if len(wrong)==1:sole[wrong[0]]+=1
        if given_wrong:given_first[given_wrong[0]]+=1
        rows.append(dict(n=n,split=m['split'],cluster=m['cluster'],aligned=aligned,automatic_clock=[a['bar'],a['direction']],wrong_dimensions=wrong,given_wrong_dimensions=given_wrong,reference_clocks=[list(c) for c in sorted(clocks)]))
    assert [stats[k] for k in ['auto_exact','auto_flat','auto_group']]==ctl['scores']
    result=dict(current_auto=ctl['scores'],stats=stats,first_error_in_actual_dependency_order=first,sole_grade_errors_at_aligned_current_clock=sole,given_reference_clock_first_errors=given_first,GT_label_counts=labels,rows=rows,scope='Scorer-only retrospective queue, no labels/IDs enter prediction and no per-case module switching. Given clocks and single-dimension changes are diagnostic only; final groups are final-frozen-cutoff scores.')
    save(destination,result);print({k:v for k,v in result.items() if k not in ['rows','GT_label_counts']},flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('study','out','destination'):p.add_argument(arg,type=Path)
    run(**vars(p.parse_args()))
