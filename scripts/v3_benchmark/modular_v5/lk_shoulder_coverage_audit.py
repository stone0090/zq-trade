"""Six explicit ranges: source-boundary coverage, not a grading benchmark."""
import argparse
from pathlib import Path
from collections import Counter,defaultdict
from .audit import read,save
from .contracts import Context,digest
from .lk_partial import legacy_cutoff
from .lk_suffix_observations import measure


def run(study,source,out):
    refs=read(out/'lk_coordinate_evidence.json');market=read(source/'读图行情.json');points=read(out/'当前逐维上下文/receipts.json')['records'];parent_refs=read(study/'V5/连续性核验/开发父窗监督.json')
    cells=read(study/'full-visits-cells.json');rows=[];counts=defaultdict(Counter)
    for r in refs['records']:
        if r['role']!='explicit_current_shoulder':continue
        n=r['n'];key=f"{n}/{r['at']}_{r['side']}";p=points[key];assert p['input_sha']==r['input_sha'];assert digest(read(Path(r['source'])))==r['annotation_sha']
        base=Context.freeze(market[str(n)],r['at'],r['side'],p['parent']);assert digest(base.dataset)==r['input_sha']
        contexts={'current_legacy_prelaunch':legacy_cutoff(base),'current_closed_parent':base}
        pr=next((x for x in parent_refs if x['n']==n and x['at']==r['at'] and x['side']==r['side']),None)
        if pr:contexts['registered_reference_parent']=Context.freeze(base.dataset,r['at'],r['side'],[pr['start'],pr['end']])
        for scope,ctx in contexts.items():
            result=measure(ctx);candidates=result.facts['candidates'];start,end=r['span'];contained=ctx.parent is not None and ctx.parent[0]<=start<=end<=ctx.parent[1]
            nearest=min(candidates,key=lambda c:abs(c['span'][0]-start)) if candidates else None
            best_iou=max((max(0,min(c['span'][1],end)-max(c['span'][0],start)+1)/(max(c['span'][1],end)-min(c['span'][0],start)+1) for c in candidates),default=None)
            exact=any(c['span']==r['span'] for c in candidates);g=next(c['reference'] for c in cells if c['n']==n and c['dim']=='lk')
            counts[scope].update(cases=1,parent_present=ctx.parent is not None,range_contained=contained,exact_suffix=exact,reference_grade_A=g=='A')
            rows.append(dict(n=n,scope=scope,reference_range=r['span'],reference_grade=g,source_field=r['source_field'],source_note=r['source_note'],annotation_sha=r['annotation_sha'],assessment=r['at'],heuristic_launch=ctx.launch,parent=ctx.parent,result=dict(status=result.status,facts=result.facts),range_contained=contained,nearest_start=nearest,start_error=abs(nearest['span'][0]-start) if nearest else None,end_error=ctx.parent[1]-end if ctx.parent else None,best_iou=best_iou,exact_suffix=exact))
    dest=out/'六条肩部范围与当前输入';save(dest/'coverage.json',dict(stats=counts,rows=rows,scope='All6 already-exposed development annotations and all A; no held-out range or negative-grade truth; not a new automatic or grading score',limitations=['Median3 support can shift a text endpoint; exact and signed errors remain explicit, no tuned tolerance','Reference-parent context is diagnostic and cannot be supplied to automatic acceptance','No full left/head/right chain is annotated','Legacy launch is an unverified heuristic; closed-parent view does not assert a launch']))
    print(dict(counts),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('study','source','out'):p.add_argument(arg,type=Path)
    run(**vars(p.parse_args()))
