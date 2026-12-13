"""Distinguish a touch from the expected side from a recovery from outside."""
from collections import Counter,defaultdict
from importlib.util import module_from_spec,spec_from_file_location
from pathlib import Path
from statistics import median

ROOT=Path(__file__).resolve().parent
p=spec_from_file_location('price_precision',ROOT/'27_报价精度单因素.py')
precision=module_from_spec(p)
p.loader.exec_module(precision)
prior=precision.prior
OUT=precision.OUT
bench=precision.bench
read,sha,save_once=bench.read,bench.sha,bench.save_once
from scripts.v3_benchmark.modular_v5.pt import normalize


def prove_rejection_approach(rows,band,unit):
    events=prior.closed_scope(rows,band,unit)
    lo,hi=band
    eps=max(abs(hi),1)*1e-8
    # Before each bar, remember the side of the last completely detached bar.
    # A gap or wick back through the band is a recovery until price first
    # establishes an actual detached candle on the inside of the parent.
    state=0
    relation=[]
    for row in rows:
        relation.append(state)
        if row['High']<lo-eps:
            state=-1
        elif row['Low']>hi+eps:
            state=1
    for event in events:
        first=event['contacts'][0]
        if event['accepted'] and (relation[first]==1 or
            (first and rows[first-1]['Close']>hi+eps and rows[first]['Open']>hi+eps)):
            event.update(accepted=False,approach_reason='arrival_from_outside')
    return events


def run():
    initial,_=bench.configure('development')
    ext=read(OUT/'开发缺覆盖原注封存.json')
    scope={r['id']:r for r in bench.scope.load_split('development')}
    meaning={'三轮有证':True,'验证不足':False,'归属仍争议':None}
    pool=[(row,r,r['grade']!='C','initial') for row,r in initial]
    pool += [(scope[r['id']],r,meaning[r['structure_status']],'additional') for r in ext['explicit_readings']]
    result=[]
    stats=defaultdict(lambda:defaultdict(Counter))
    for row,r,expected,origin in pool:
        a,b=r['parent']
        bars=normalize(row['dataset']['bars'][a:b+1],r['side'])
        lo,hi=r['bands'][0]
        band=precision.quote_band((lo,hi) if r['side']=='long' else (-hi,-lo))
        unit=max(float(median(x['High']-x['Low'] for x in bars[-64:])),1e-8)
        measured={}
        for label,f in (('all_touches',prior.closed_scope),('from_inside',prove_rejection_approach)):
            groups=f(bars,band,unit)
            history=[{**e,'peak':e['peak']+a,'away':e['away']+a,
                      'contacts':[i+a for i in e['contacts']]} for e in groups]
            accepted=[e for e in history if e['accepted']]
            pass_gate=len(accepted)>=3
            pairs,anchors=bench.statistics(r.get('witness_sets',[]),r.get('pairs',[]),accepted)
            for scope in ('all',origin,r['side'],r['grade']):
                stats[scope][label].update(n=1,positive=expected is True,negative=expected is False,
                    true_positive=expected is True and pass_gate,false_accept=expected is False and pass_gate,
                    correct_reject=expected is False and not pass_gate,touched_pairs=len(pairs),
                    pair_hit=sum(t['correct'] for t in pairs),witness_hit=any(q['all_distinct'] for q in anchors),
                    rejected_touches=sum(e.get('approach_reason')=='arrival_from_outside' for e in history))
            measured[label]=dict(qualified=pass_gate,events=history)
        result.append(dict(id=r['id'],n=r['n'],side=r['side'],symbol=row['dataset']['symbol'],grade=r['grade'],
                          expected=expected,ref_band=r['bands'][0],results=measured))
    save_once(OUT/'development-真实从哪侧进带.json',dict(rows=result,summary=stats,
                  parent_trial=sha(OUT/'development-报价精度与真实触位.json'),
                  code=sha(Path(__file__).resolve())))
    for label,d in stats.items():
        print(label,{k:dict(x) for k,x in d.items()},flush=True)


if __name__=='__main__':
    run()

