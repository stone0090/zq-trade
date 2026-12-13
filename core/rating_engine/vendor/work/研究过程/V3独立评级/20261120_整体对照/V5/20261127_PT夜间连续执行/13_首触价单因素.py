"""Apply one verified first-touch correction to the frozen PT line candidate."""
from collections import Counter,defaultdict
from importlib.util import module_from_spec,spec_from_file_location
from pathlib import Path
from unittest.mock import patch
import sys

ROOT=Path(__file__).resolve().parent


def load(name,source):
    s=spec_from_file_location(name,ROOT/source)
    mod=module_from_spec(s)
    s.loader.exec_module(mod)
    return mod


order=load('order_factor','10_排序单因素.py')
bench=order.bench
OUT=bench.FORENSICS
read,sha,save_once=bench.read,bench.sha,bench.save_once
import pt_horizontal_line as pt_line
from scripts.v3_benchmark.modular_v5.pt_episodes import tests as original_events

LOCK=OUT/'首触价单因素封存.json'


def first_open(rows,band,unit):
    traced=original_events(rows,band,unit)
    eps=max(abs(band[1]),1)*1e-8
    for e in traced:
        if e['peak']==0 and rows[0]['Open']<=band[1]+eps:
            e['approached']=True
            e['accepted']=bool(e['retained'] and e['depth']>=2.)
    return traced


def predict(ctx, corrected):
    if corrected:
        with patch.object(pt_line,'tests',first_open):
            line=pt_line.analyze(ctx)
    else:
        line=pt_line.analyze(ctx)
    if line.status!='measured':
        return None,None
    top=order.ranking(order.considered(line.facts),line.facts,ctx)['launch_side']
    return top,top if top['eligible'] else None


def hit(ctx,r,ret,align):
    candidate,selected=ret
    if not ctx or not align:
        return False
    return (candidate is not None and selected is None if r['grade']=='C' else bench.inside(selected,r))


def phase(role):
    role_lock = OUT/'候选验证时点封存.json'
    config=dict(code=sha(Path(__file__).resolve()),rank_code=sha(Path(order.__file__)),
                first_seal=sha(bench.LOCK),rank_seal=sha(order.LOCK),
                development_witness_test=sha(OUT/'development-给准价带分轮单因素.json'))
    if role=='development':
        save_once(LOCK,config)
    else:
        assert role=='validation' and read(LOCK)==config
        assert read(role_lock)['correction_dev']==sha(OUT/'development-首触价单因素.json')
    cases,_=bench.configure(role)
    aggregate=defaultdict(lambda:defaultdict(Counter))
    records=[]
    for row,r in cases:
        receipt={}
        for arm in ('reference_DL','machine_parent_same_clock','machine_clock_DL'):
            ctx,aligned,reason=bench.coordinate(row,r,arm)
            before=predict(ctx,False) if ctx else (None,None)
            after=predict(ctx,True) if ctx else (None,None)
            same=arm!='machine_clock_DL' or aligned
            previous,current=hit(ctx,r,before,same),hit(ctx,r,after,same)
            positive=r['grade']!='C'
            first,second=before[1],after[1]
            pair_before,_=bench.statistics([],r['pairs'],first['accepted'] if first else [])
            pair_after,_=bench.statistics([],r['pairs'],second['accepted'] if second else [])
            for label in ('all',r['origin'],r['side'],r['grade']):
                counts=aggregate[label][arm]
                counts.update(n=1,positive=positive,negative=not positive,
                              before=previous,after=current,good_added=current and not previous,
                              good_lost=previous and not current,
                              positive_before=positive and previous,positive_after=positive and current,
                              pairs=len(pair_before),pairs_before=sum(x['correct'] and same for x in pair_before),
                              pairs_after=sum(x['correct'] and same for x in pair_after),
                              false_accept_before=not positive and bool(first),
                              false_accept_after=not positive and bool(second))
            receipt[arm]=dict(before=before,after=after,hit_before=previous,hit_after=current,aligned=aligned)
        records.append(dict(n=r['n'],id=r['id'],symbol=row['dataset']['symbol'],grade=r['grade'],
                            side=r['side'],outcomes=receipt))
    save_once(OUT/(role+'-首触价单因素.json'),dict(summary=aggregate,lock_sha=sha(LOCK),cases=records))
    for k,v in aggregate['all'].items():
        print(k,dict(v),flush=True)


if __name__=='__main__':
    phase(*sys.argv[1:])

