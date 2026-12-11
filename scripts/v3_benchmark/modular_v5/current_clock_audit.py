"""Use refreshed point receipts solely to score already-frozen market clocks."""
import argparse
from pathlib import Path
from collections import Counter,defaultdict
from .audit import read,save
from .contracts import digest,score_case
from .clock_exact_audit import locked_clocks


def run(study,source,out):
    dest=out/'当前入口整例复核';read(dest/'spec.json');control=read(out/'active_research_control.json')
    points=read(out/'当前逐维上下文/receipts.json')
    assert points['recipe']==control['variant']=='modular-pt-candidate-witness-v4'
    assert points['checks']['automatic_grade_equivalence']==182
    meta=read(study/'manifest.json');cells=read(study/'full-visits-cells.json');market=read(source/'读图行情.json')
    base=read(Path(control['predictions']));clocks=locked_clocks(study,out)
    clocks['consensus3']={n:(r['bar'],r['direction']) for n,r in read(out/'入口三视角表决/market_predictions.json').items()}
    rows=[];stats=defaultdict(Counter)
    for name,coords in clocks.items():
        assert set(coords)==set(base)
        for m in meta:
            n=m['n'];key=str(n);b=base[key];clock=tuple(coords[key]);cs=[c for c in cells if c['n']==n]
            assert digest(market[key])==m['sha']
            hits={}
            for c in cs:
                r=points['records'][f"{n}/{c['at']}_{c['side']}"]
                assert r['input_sha']==c['input_sha']
                hits[c['dim']]=clock==(c['at'],c['side']) and r['grades'][c['dim']]==c['reference']
            old=score_case(b,cs);new=all(hits.values());changed=clock!=(b['bar'],b['direction'])
            for scope in ('all',m['split']):stats[name+'/'+scope].update(cases=1,cells=len(cs),old_exact=old['exact'],new_exact=new,old_flat=old['correct'],new_flat=sum(hits.values()),gain=new and not old['exact'],loss=old['exact'] and not new,changed=changed)
            if changed:rows.append(dict(arm=name,n=n,split=m['split'],old_clock=[b['bar'],b['direction']],new_clock=list(clock),old_exact=old['exact'],new_exact=new,old_hits=old['hits'],new_hits=hits))
        assert [stats[name+'/all'][k] for k in ('old_exact','old_flat')]==control['scores'][:2]
    save(dest/'score.json',dict(stats=stats,changes=rows,scope='All182 automatic market-selected clocks are frozen prior outputs. Refreshed point receipts are scorer-only. Final groups require full replay after choosing a global arm; no per-case oracle selection.'))
    print(dict(stats),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('study','source','out'):p.add_argument(arg,type=Path)
    run(**vars(p.parse_args()))
