"""Check true close-side acceptance before recovering an event representative."""
from collections import Counter,defaultdict
from importlib.util import module_from_spec,spec_from_file_location
from pathlib import Path
from statistics import median
from unittest.mock import patch

ROOT=Path(__file__).resolve().parent
spec=spec_from_file_location('visit_review',ROOT/'17_同组反应代表.py')
review=module_from_spec(spec)
spec.loader.exec_module(review)
bench=review.bench
OUT=bench.FORENSICS
SOURCE=OUT/'development-固定反应组更换代表.json'
read,sha,save_once=bench.read,bench.sha,bench.save_once
from scripts.v3_benchmark.modular_v5.pt import normalize
from pt_horizontal_line import analyze
import pt_horizontal_line as pt_line


def confirmed_contact(rows,band,unit):
    initial=review.pipeline.first_open(rows,band,unit)
    output=review.adjusted(rows,band,unit)
    eps=max(abs(band[1]),1)*1e-8
    for older,current in zip(initial,output,strict=True):
        if not older['accepted'] and current['accepted']:
            side_holds=[rows[k]['Close']>band[1]+eps for k in range(current['contacts'][0],current['away'])]
            if any(a and b for a,b in zip(side_holds,side_holds[1:])):
                current.update(older,repr_ignored_due_to='two_settlements_outside_during_contact')
    return output


def closed_scope(rows,band,unit):
    """Reroute unchanged historical accepted tests through the same reset guard."""
    output=confirmed_contact(rows,band,unit)
    for e in output:
        if e['accepted'] and e['peak']>=e['away']:
            raise ValueError('Accepted representative must precede full departure')
    return output


def evaluate(role):
    assert role=='development'
    rows,_=bench.configure(role)
    seed=read(SOURCE)
    assert seed['sources']['tested_code']==sha(ROOT/'17_同组反应代表.py')
    counts=defaultdict(lambda:defaultdict(Counter))
    output=[]
    for row,r in rows:
        left,right=r['parent']
        base=normalize(row['dataset']['bars'][left:right+1],r['side'])
        lo,hi=r['bands'][0]
        band=[lo,hi] if r['side']=='long' else [-hi,-lo]
        unit=max(float(median(x['High']-x['Low'] for x in base[-64:])),1e-8)
        positive=r['grade']!='C'
        ctx,_,_=bench.coordinate(row,r,'reference_DL')
        proposals={}
        controls={
            'first_touch':review.pipeline.first_open,
            'same_group':review.adjusted,
            'confirmed_contact':closed_scope,
        }
        for name,measure in controls.items():
            all_events=measure(base,band,unit)
            active=[{**e,'peak':left+e['peak'],'away':left+e['away'],
                        'contacts':[j+left for j in e['contacts']]} for e in all_events if e['accepted']]
            pairs,triples=bench.statistics(r['witness_sets'],r['pairs'],active)
            with patch.object(pt_line,'tests',measure):
                z=analyze(ctx)
            order=review.pipeline.order
            raw=order.ranking(order.considered(z.facts),z.facts,ctx)['launch_side']
            eligible=raw['eligible']
            hit=bool(eligible and bench.inside(raw,r)) if positive else not eligible
            for k in ('all',r['origin'],r['side'],r['grade']):
                counts[k][name].update(n=1,positive=positive,negative=not positive,
                    given_pass=positive and len(active)>=3,given_false_accept=not positive and len(active)>=3,
                    paired=len(pairs),paired_hit=sum(p['correct'] for p in pairs),
                    named_positive=positive and bool(triples),
                    named_pass=positive and any(p['all_distinct'] for p in triples),
                    selected_hit=positive and hit, selected_false=not positive and eligible, hits=hit)
            proposals[name]=dict(center=raw['center'],qualifies=eligible,arrival=active,hit=hit)
        output.append(dict(n=r['n'],id=r['id'],symbol=row['dataset']['symbol'],grade=r['grade'],
                           reference=r['bands'],side=r['side'],options=proposals))
    save_once(OUT/'development-保留触位前核实体驻外.json',dict(rows=output,summary=counts,
                  experiment_sha=sha(Path(__file__).resolve()),reference_frozen=sha(bench.REFERENCE_SEAL)))
    for k,v in counts['all'].items():
        print(k,dict(v),flush=True)


if __name__=='__main__':
    import sys
    evaluate(sys.argv[1])

