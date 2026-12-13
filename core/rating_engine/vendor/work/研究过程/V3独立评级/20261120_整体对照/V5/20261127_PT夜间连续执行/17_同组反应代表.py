"""Test event representation without changing band, contacts or retreat."""
from collections import Counter,defaultdict
from importlib.util import module_from_spec,spec_from_file_location
from pathlib import Path
from statistics import median
import sys

ROOT=Path(__file__).resolve().parent
p=spec_from_file_location('first_touch',ROOT/'13_首触价单因素.py')
pipeline=module_from_spec(p)
p.loader.exec_module(pipeline)
bench=pipeline.bench
OUT=bench.FORENSICS
read,sha,save_once=bench.read,bench.sha,bench.save_once
from scripts.v3_benchmark.modular_v5.pt import normalize


def adjusted(rows,band,unit):
    events=pipeline.first_open(rows,band,unit)
    hi=band[1]
    eps=max(abs(hi),1)*1e-8
    for group in events:
        if group['accepted'] or group['depth']<2:
            continue
        touch_group=group['contacts']
        # A body that stayed outside marks a price layer change. An earlier
        # contact in this group cannot be used to turn it into a rejection.
        for k in range(touch_group[0],group['away']-1):
            if (min(rows[k]['Open'],rows[k]['Close'])>hi+eps and
                    min(rows[k+1]['Open'],rows[k+1]['Close'])>hi+eps):
                break
        else:
            candidates=[j for j in touch_group
                        if rows[j]['Open']<=hi+eps and rows[j]['Close']<=hi+eps
                        and (j==0 or rows[j-1]['Close']<=hi+eps)]
            if candidates:
                k=max(candidates,key=lambda j:(rows[j]['High'], -j))
                group.update(peak=k,approached=True,retained=True,accepted=True,
                             representative='same_visit_retaining_contact')
    return events


def study():
    cases,_=bench.configure('development')
    summary=defaultdict(lambda:defaultdict(Counter))
    receipts=[]
    modes={'earliest_window_touch':pipeline.first_open,'same_group_witness':adjusted}
    for row,r in cases:
        a,b=r['parent']
        quotes=normalize(row['dataset']['bars'][a:b+1],r['side'])
        lo,hi=r['bands'][0]
        signed=(lo,hi) if r['side']=='long' else (-hi,-lo)
        unit=max(float(median(z['High']-z['Low'] for z in quotes[-64:])),1e-8)
        result={}
        positive=r['grade']!='C'
        for label,func in modes.items():
            active=[{**g,'peak':a+g['peak'],'away':a+g['away'],'contacts':[a+j for j in g['contacts']]}
                    for g in func(quotes,signed,unit) if g['accepted']]
            pairs, witnesses=bench.statistics(r['witness_sets'],r['pairs'],active)
            fit=len(active)>=3
            for key in ('all',r['side'],r['origin'],r['grade']):
                summary[key][label].update(n=1,positive=positive,negative=not positive,
                    positive_pass=positive and fit,negative_false=not positive and fit,
                    total_pairs=len(pairs),pairs_hit=sum(e['correct'] for e in pairs),
                    total_named=bool(witnesses) and positive,
                    named_right=positive and any(e['all_distinct'] for e in witnesses))
            result[label]=dict(events=active,pairs=pairs,known=witnesses,eligible=fit)
        receipts.append(dict(n=r['n'],id=r['id'],symbol=row['dataset']['symbol'],
                             side=r['side'],grade=r['grade'],results=result))
    save_once(OUT/'development-固定反应组更换代表.json',dict(summary=summary,rows=receipts,
                sources=dict(reference=sha(bench.REFERENCE_SEAL),history=sha(pipeline.LOCK),
                             tested_code=sha(Path(__file__).resolve()))))
    for k,v in summary['all'].items():
        print(k,dict(v),flush=True)


if __name__=='__main__':
    assert sys.argv[1:] == ['development']
    study()

