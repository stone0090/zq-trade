"""Isolate ranking on the frozen proposal pool. No candidate or grade changes."""
from collections import Counter, defaultdict
from importlib.util import module_from_spec,spec_from_file_location
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parent
spec=spec_from_file_location('first_round', ROOT/'09_首轮选线单因素.py')
bench=module_from_spec(spec)
spec.loader.exec_module(bench)
import numpy as np
OUT=bench.FORENSICS
LOCK=OUT/'排序单因素封存.json'
METHODS=('frozen','outermost','launch_side','real_contact')
read,sha,save_once=bench.read,bench.sha,bench.save_once


def considered(result):
    """Pool for the controlled factor. Measured evidence stays intact."""
    return result['shared_nomination']['pool']


def signed_prices(context):
    sign=1 if context.side=='long' else -1
    bars=context.dataset['bars']
    a,b=context.parent
    parent=bars[a:b+1]
    close=np.asarray([sign*r['Close'] for r in parent])
    highs=np.asarray([sign*r['High' if sign==1 else 'Low'] for r in parent])
    past_close=close[-1]
    live=bars[b+1:]
    later=np.asarray([sign*r['Close'] for r in live])
    return sign,a,b,close,highs,past_close,later


def ranking(pool,result,ctx):
    sign,a,b,close,highs,last,later=signed_prices(ctx)
    unit=result['unit']
    origin_target=float(np.quantile(highs,.95))
    def feature(item):
        center=sign*item['center']
        lo,hi=sorted(sign*x for x in item['band'])
        old_acceptable = item['eligible']
        held_beyond = len(later)>0 and last<=hi and later[-1]>hi
        near_action = bool(held_beyond or (center>=last and center<=origin_target))
        # Contact price is the side-specific excursion at the final candle
        # in each supported reaction, not a price registered in the rubric.
        visits = [float(highs[x['peak']-a]) for x in item['accepted']]
        detach = (np.median(visits)-center)/unit if visits else np.inf
        return center,old_acceptable,near_action,abs(float(detach))
    features=[feature(row) for row in pool]
    def ordered(key):
        return pool[max(range(len(pool)),key=lambda i:key(*features[i]))]
    return dict(
        frozen=pool[0],
        outermost=ordered(lambda center,ok,near,contact:(ok,center,-contact)),
        launch_side=ordered(lambda center,ok,near,contact:(ok,near,center,-contact)),
        real_contact=ordered(lambda center,ok,near,contact:(ok,near,-contact,center)),
    )


def phase(role,chosen=None):
    benchmark=read(bench.LOCK)
    assert benchmark==bench.lock_contents()
    files={str(p):sha(p) for p in (bench.LOCK,Path(__file__).resolve())}
    config=dict(files=files, variants=list(METHODS), primary='positive_selected_in_reference_band',
                protected='false acceptance on references with PT=C')
    if role=='development':
        save_once(LOCK,config)
    else:
        assert role=='validation' and chosen in METHODS
        assert read(LOCK)==config
        frozen=read(OUT/'排序候选选择封存.json')
        assert chosen==frozen['selected']
        assert frozen['development_result_sha']==sha(OUT/'development-排序单因素.json')
    rows,_=bench.configure(role)
    counters=defaultdict(lambda: defaultdict(Counter))
    receipts=[]
    compare=METHODS if role=='development' else ('frozen',chosen)
    for row,r in rows:
        out={}
        for stage in ('reference_DL','machine_parent_same_clock','machine_clock_DL'):
            ctx, aligned, reason=bench.coordinate(row,r,stage)
            fit=bench.analyze(ctx) if ctx else None
            options=ranking(considered(fit.facts),fit.facts,ctx) if fit and fit.status=='measured' else {}
            votes={}
            for mode in compare:
                c=options.get(mode)
                selected=c if c and c['eligible'] else None
                usable=stage!='machine_clock_DL' or aligned
                positive=r['grade']!='C'
                picked=selected is not None
                hit=bool(bench.inside(selected,r) and usable) if positive else bool(not picked and c and usable)
                given_witnesses = r['witness_sets']
                pair,triples=bench.statistics(given_witnesses,r['pairs'],selected['accepted'] if picked else [])
                joint = bool(hit and any(q['all_distinct'] for q in triples))
                for label in ('all',r['origin'],r['side'],r['grade']):
                    value=counters[label][stage+'/'+mode]
                    value.update(n=1,positive=positive,negative=not positive,
                                 eligible=picked,hit=hit,positive_hit=positive and hit,
                                 negative_hit=not positive and hit, false_accept=not positive and picked,
                                 with_named=positive and bool(given_witnesses), joint_hit=positive and joint,
                                 pairs_total=len(pair) if positive else 0,
                                 pairs_hits=sum(x['correct'] for x in pair) if positive and usable else 0,
                                 measured=bool(c))
                votes[mode]=dict(hit=hit,selected=selected,candidate=c and c['center'],
                                 witness_joint=joint, pair=pair)
            out[stage]=dict(results=votes,aligned=aligned,parent=ctx.parent if ctx else None)
        receipts.append(dict(n=r['n'],id=r['id'],symbol=row['dataset']['symbol'],grade=r['grade'],
                             origin=r['origin'],side=r['side'],reference=r['bands'],results=out))
    data=dict(role=role, n=len(rows), configuration_sha=sha(LOCK), summary=counters,cases=receipts)
    save_once(OUT/(role+'-排序单因素.json'),data)
    for key, value in counters['all'].items():
        print(key,dict(value),flush=True)


if __name__=='__main__':
    phase(*sys.argv[1:])

