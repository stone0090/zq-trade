"""Separate decimal quote equivalence from PT modeling."""
from collections import Counter,defaultdict
from importlib.util import module_from_spec,spec_from_file_location
from pathlib import Path
from statistics import median

ROOT=Path(__file__).resolve().parent
p=spec_from_file_location('prior',ROOT/'18_触价代表先核收盘.py')
prior=module_from_spec(p)
p.loader.exec_module(prior)
bench=prior.bench
OUT=bench.FORENSICS
read,sha,save_once=bench.read,bench.sha,bench.save_once

import numpy as np
from scripts.v3_benchmark.modular_v5.pt import normalize


def quote_band(band):
    """An archived float32 price at the same displayed decimal counts as contact."""
    lo,hi=band
    return [min(lo,float(np.float32(lo))),max(hi,float(np.float32(hi)))]


def run():
    original,_=bench.configure('development')
    more=read(OUT/'开发缺覆盖原注封存.json')
    scope={row['id']:row for row in bench.scope.load_split('development')}
    mappings={'三轮有证':True,'验证不足':False,'归属仍争议':None}
    sets=[(row,r,r['grade']!='C','initial') for row,r in original]
    sets.extend((scope[r['id']], r, mappings[r['structure_status']],'supplement')
                for r in more['explicit_readings'])
    vals=defaultdict(lambda:defaultdict(Counter))
    affected=[]
    for row,r,expected,name in sets:
        a,b=r['parent']
        bars=normalize(row['dataset']['bars'][a:b+1],r['side'])
        unit=max(float(median(x['High']-x['Low'] for x in bars[-64:])),1e-8)
        lo,hi=r['bands'][0]; ordered=[lo,hi] if r['side']=='long' else [-hi,-lo]
        result={}
        for label,outward in (('prior',ordered),('quote32',quote_band(ordered))):
            events=prior.closed_scope(bars,outward,unit)
            good=[{**e,'peak':a+e['peak'],'away':a+e['away'],'contacts':[i+a for i in e['contacts']]}
                  for e in events if e['accepted']]
            pairs,known=bench.statistics(r.get('witness_sets',[]),r.get('pairs',[]),good)
            matches=len(good)>=3
            for tag in ('all',name,r['side']):
                vals[tag][label].update(n=1,positives=expected is True,negatives=expected is False,
                    positive_pass=expected is True and matches,veto=expected is False and not matches,
                    false_accept=expected is False and matches,pairs=len(pairs),
                    pair_hit=sum(e['correct'] for e in pairs),
                    named_pass=expected is True and any(x['all_distinct'] for x in known))
            result[label]=dict(passed=matches,active=good)
        if result['prior']!=result['quote32']:
            affected.append(dict(id=r['id'],n=r['n'],symbol=row['dataset']['symbol'],band=r['bands'][0],
                              expected=expected,prior=ordered,numerically_equivalent=quote_band(ordered),results=result))
    save_once(OUT/'development-报价精度与真实触位.json',dict(summary=vals,changed=affected,
                 experiment_sha=sha(Path(__file__).resolve()),refs=sha(bench.REFERENCE_SEAL)))
    for key,t in vals.items():
        print(key,{k:dict(v) for k,v in t.items()},flush=True)


if __name__=='__main__':
    run()

