"""Compare causal PT reaction evidence against fixtures and old development notes."""
from collections import Counter,defaultdict
from importlib.util import module_from_spec,spec_from_file_location
from pathlib import Path
from statistics import median
import sys

ROOT=Path(__file__).resolve().parent

def load(name,path):
    spec=spec_from_file_location(name,ROOT/path)
    mod=module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

combined=load('evidence_trial','29_合并证据候选.py')
bench=combined.bench
from pt_reaction_stream import measure
from pt_component import pick
from scripts.v3_benchmark.modular_v5.pt import normalize

OUT=bench.FORENSICS


def fixture(peaks,edits=None):
    closes=[98.0+.15*((i%7)-3)/3 for i in range(120)]
    for at in peaks:
        values=[99.05,99.5,99.65,99.30,98.65,98.05]
        closes[at-2:at+4]=values
    opens=[closes[0],*closes[:-1]]
    result=[dict(Open=o,High=max(o,c)+.12,Low=min(o,c)-.12,Close=c)
            for o,c in zip(opens,closes)]
    for at in peaks:
        result[at]['High']=100.
    for at,bar in (edits or {}).items():
        result[at]=dict(zip(('Open','High','Low','Close'),bar,strict=True))
    return result


def synthetic():
    base_band=(99.90,100.10)
    unit=.33
    control=fixture((25,52,86))
    twotests=fixture((25,52),{
        53:(99.65,100.,99.20,99.54),54:(99.54,100.,99.01,99.23),
        55:(99.23,100.,98.75,99.14),56:(99.14,99.35,98.15,98.30)})
    first=fixture((50,90),{0:(99.5,100.,99.26,99.53),1:(99.53,99.72,98.22,98.35)})
    returns=fixture((50,90),{0:(100.4,100.65,99.15,99.50),1:(99.5,99.76,98.13,98.23)})
    inconclusive=fixture((25,52),{119:(99.5,100.,99.35,99.78)})
    exterior=fixture((25,52),{82:(99.46,101.1,99.29,100.7),83:(100.58,101.24,100.32,100.8),
                              84:(100.7,101.2,99.4,99.55),85:(99.55,99.75,98.12,98.35)})
    gap=fixture((25,52),{86:(100.5,100.68,99.6,99.75),87:(99.75,100.,99.3,99.6),
                         88:(99.6,99.74,98.01,98.2)})
    wick=fixture((25,52),{80:(99.3,100.,99.20,99.62),81:(99.62,99.71,97.3,99.44),
                          82:(99.44,100.,99.12,99.65),83:(99.65,99.74,97.4,99.42),
                          84:(99.42,100.,99.01,99.50)})
    scenarios={
        'three_detached':(control,3,0,False),'one_cluster_is_one':(twotests,2,0,False),
        'proven_first_bar_wick_from_inside':(first,3,0,False),
        'old_side_first_bar_recovery':(returns,2,0,False),
        'unclosed_evidence_last_reaction':(inconclusive,2,0,True),
        'old_tests_preserved_after_release_and_return':(exterior,2,1,False),
        'gap_duplicate_visits_do_not_add_rejection':(gap,2,0,False),
        'isolated_deep_wicks_one_later_settled_departure':(wick,3,0,False)}
    results={}
    for name,(rows,want,releases,pending) in scenarios.items():
        for b in rows:
            assert b['Low']<=min(b['Open'],b['Close'])<=max(b['Open'],b['Close'])<=b['High'],name
        observed=measure(rows,base_band,unit)
        outcome=(len(observed['standard']),len(observed['transitions']),bool(observed['pending']))
        assert outcome==(want,releases,pending),(name,outcome,observed)
        for n in range(1,len(rows)):
            asof=measure(rows[:n],base_band,unit)
            assert asof['events']==[e for e in observed['events'] if e['completed_at']<n],(name,n)
            assert asof['transitions']==[e for e in observed['transitions'] if e['confirmed']<n],(name,n)
        inverse=[dict(Open=-q['Open'],High=-q['Low'],Low=-q['High'],Close=-q['Close']) for q in rows]
        assert measure(normalize(inverse,'short'),base_band,unit)==observed
        results[name]=dict(accepted=want,releases=releases,pending=pending,
                           every_prefix_used_only_visible_candles=True)
    return results


def local_scope(ctx,band,unit):
    a,b=ctx.parent
    rows=normalize(ctx.dataset['bars'][a:b+1],ctx.side)
    signed=band if ctx.side=='long' else [-band[1],-band[0]]
    obs=measure(rows,signed,unit)
    def absolute(events):
        return [dict(**{**e,'peak':e['peak']+a,'away':e['away']+a,'contacts':[i+a for i in e['contacts']]})
                for e in events]
    standard=obs['standard']
    same_era=[e for e in standard if e['era']==obs['final_era']]
    all_observed=sorted(standard+obs['with_incursion'],key=lambda e:e['completed_at'])
    return dict(stream_all=absolute(standard),stream_current=absolute(same_era),
                stream_with_incursion=absolute(all_observed)),obs


def trial():
    tests=synthetic()
    initial,_=bench.configure('development')
    add=bench.read(OUT/'开发缺覆盖原注封存.json')
    source={x['id']:x for x in bench.scope.load_split('development')}
    meaning={'三轮有证':True,'验证不足':False,'归属仍争议':None}
    rows=[(raw,r,r['grade']!='C','initial') for raw,r in initial]
    rows.extend((source[r['id']],r,meaning[r['structure_status']],'supplement') for r in add['explicit_readings'])
    stats=defaultdict(lambda:defaultdict(Counter))
    cases=[]
    for raw,r,truth,cohort in rows:
        ctx,_,_=bench.coordinate(raw,r,'reference_DL')
        result,chosen=pick(ctx)
        unit=result.facts['unit']
        fixed,obs=local_scope(ctx,r['bands'][0],unit)
        automatic,auto_obs=local_scope(ctx,chosen['band'],unit)
        prior=combined.given_line(ctx,r['bands'][0],'actual_arrival')
        fixed['current_given_line_method']=prior
        automatic['current_given_line_method']=chosen['accepted'] if chosen['eligible'] else []
        report={}
        for label,facts in fixed.items():
            abc=automatic[label]
            known_gate=len(facts)>=3
            gate=len(abc)>=3 and chosen['box_edge'] and chosen['current']
            exact=gate and bench.inside(chosen,r)
            pair,proof=bench.statistics(r.get('witness_sets',[]),r.get('pairs',[]),facts)
            for cat in ('all',cohort,r['grade'],r['side']):
                stats[cat][label].update(n=1,positive=truth is True,negative=truth is False,
                     known_band_three=truth is True and known_gate,known_band_false_reject=truth is True and not known_gate,
                     known_band_false_accept=truth is False and known_gate,
                     known_band_pairs=len(pair),known_band_pairs_right=sum(p['correct'] for p in pair),
                     known_band_full_witness=truth is True and any(p['all_distinct'] for p in proof),
                     fixed_original_auto_line_hits=truth is True and exact,fixed_automatic_line_false=truth is False and gate)
            report[label]=dict(known_indices=[x['peak'] for x in facts],
                               chosen_indices=[x['peak'] for x in abc],known_qualified=known_gate,
                               selected_qualified=gate,pairs=pair,targets=proof)
        cases.append(dict(id=r['id'],n=r['n'],dir=r['side'],grade=r['grade'],expected=truth,
                          known_pending=bool(obs['pending']),auto_pending=bool(auto_obs['pending']),measurements=report))
    bench.save_once(OUT/'development-逐根试价时序验证.json',dict(
              algorithm=bench.sha(OUT/'pt_reaction_stream.py'),code=bench.sha(Path(__file__)),
              tests=tests,metrics=stats,rows=cases))
    for k,v in stats.items():
        print(k,{method:dict(q) for method,q in v.items()},flush=True)


if __name__=='__main__':
    if sys.argv[1]=='fixtures':
        print(synthetic())
    else:
        assert sys.argv[1]=='development'
        trial()
