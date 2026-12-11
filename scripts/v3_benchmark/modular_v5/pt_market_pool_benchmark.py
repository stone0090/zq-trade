"""Current market pool audit; reference bands enter the scorer only.

The existing65 development bands have source-heldout selectors. They do not
constitute new blind validation or teacher truth. No grading model is fitted.
"""
import argparse
from collections import Counter,defaultdict
from dataclasses import asdict
from pathlib import Path
from .audit import read,save
from .contracts import Context,digest
from .clock_parent_span_benchmark import verify_sources
from .clock_cohort_coverage import clock_layers
from .research_runtime_v14 import load
from .pt_market_pool import PTMarketPool
from v5_pressure_pairs import contains_price


def alignment(key,observation,band,highs):
    facts=observation['facts'];options=facts['candidates'];winner=facts['winner_index']
    lower,upper=band
    if not lower<=upper:raise ValueError('Reference interval must be ordered')
    inside=[c for c in options if lower<=c['center']<=upper]
    selected=options[winner];distance=lambda c:max(lower-c['center'],0.,c['center']-upper)/facts['unit']
    return dict(key=key,band=band,parent=observation['spans']['parent_hypothesis'],
        selected_center=selected['center'],selected_coords=selected['coords'],
        selected_cost=selected['selection_cost'],pool_count=len(options),
        pool_covered=bool(inside),selected_inside=lower<=selected['center']<=upper,
        category='selected_inside' if selected in inside else 'covered_but_not_selected' if inside else 'absent_from_pool',
        selected_interval_distance_units=distance(selected),
        nearest_interval_distance_units=min(map(distance,options)),
        quoted_endpoint_selected_inside=contains_price(selected['center'],band,highs),
        quoted_endpoint_pool_covered=any(contains_price(c['center'],band,highs) for c in options),
        matching_candidates=[dict(**c,rank=1+sum(o['selection_cost']<c['selection_cost'] for o in options)) for c in inside])


def run(study,source,out):
    dest=out/'PT当前价格对象分解审计';spec=read(dest/'spec.json');verify_sources(spec)
    ctl=read(out/'active_research_control.json');assert ctl['scores']==[62,330,135]
    points=read(Path(ctl['context_receipts']))['records'];inputs=read(out/'PT当前数值候选训练域2x2/runtime_inputs.json')
    profiles=read(study/'learned-events.json');market=read(source/'读图行情.json')
    meta={m['n']:m for m in read(study/'manifest.json')}
    bundles={name:load(study,name) for name in {p['profile'] for p in profiles.values()}}
    producer=PTMarketPool();path=dest/'partial_market_pools.json';saved=read(path) if path.exists() else dict(spec_sha=digest(spec),records={})
    assert saved['spec_sha'] in [digest(spec),*spec.get('prior_market_pool_spec_digests',[])];observations=saved['records'];checks=Counter()
    for key,p in points.items():
        n=key.split('/')[0];bundle=bundles[profiles[n]['profile']];b4=clock_layers(bundle.previous.previous)[-1]
        assert meta[int(n)]['cluster'] not in b4.pt['train_sources']
        context=Context.freeze(market[n],p['at'],p['side']);assert digest(context.dataset)==p['input_sha']
        if key not in observations:
            result=producer.produce(context,b4.pt['selector']);observations[key]=asdict(result)
            save(path,saved)
            if len(observations)%30==0:print('market pools',len(observations),'/',len(points),flush=True)
        result=observations[key];prior=inputs[key]
        assert result['context_key']==context.key and result['status']==prior['status']
        assert result['spans']==prior['spans']
        if result['status']=='measured':
            for field in ('selected_center','selected_band','selected_coords','unit','launch_hypothesis'):
                assert result['facts'][field]==prior['facts'][field],(key,field)
            checks['measured_exact_existing_object']+=1
        else:
            assert result['facts']==prior['facts'];checks[prior['facts']['reason']]+=1
        checks['closed_input_and_source_exclusion_verified']+=1
    # No reference interval is read before every market pool has been sealed.
    save(dest/'market_pools.json',saved);save(dest/'controls.json',checks)
    refs=read(study/'V5/连续性核验/整理中断与承接/主价带中心及宽度隔离回放.json')['rows']
    parents={r['n']:r for r in read(study/'V5/连续性核验/开发父窗监督.json')}
    cells=read(study/'full-visits-cells.json');bottleneck=read(out/'阶段55_PT_LK四十九例模块账本.json')['rows']
    case49={r['n'] for r in bottleneck};rows=[];stats=defaultdict(Counter)
    for ref in refs:
        n=ref['n'];parent=parents[n];key=f"{n}/{parent['at']}_long";assert meta[n]['split']=='development'
        assert observations[key]['status']=='measured'
        grade=next(c for c in cells if c['n']==n and c['dim']=='pt' and c['at']==parent['at'] and c['side']=='long')
        highs={b['High'] for b in market[str(n)]['bars'][:parent['at']+1]}
        r=alignment(key,observations[key],ref['arms']['given_both']['band'],highs)
        r.update(n=n,split='development',source_cluster=meta[n]['cluster'],
            current_PT=points[key]['grades']['pt'],reference_PT=grade['reference'],
            PT_grade_correct=points[key]['grades']['pt']==grade['reference'],
            in_same_clock_PT_LK49=n in case49,
            reference_parent=[parent['start'],parent['end']])
        rows.append(r)
        scopes=['all','same_clock_PT_LK49'] if n in case49 else ['all']
        for scope in scopes:
            z=stats[scope];z.update(total=1,pool_covered=r['pool_covered'],selected_inside=r['selected_inside'],PT_grade_correct=r['PT_grade_correct'])
            z['category_'+r['category']]+=1
            z[r['category']+('_PT_correct' if r['PT_grade_correct'] else '_PT_wrong')]+=1
            z.update(quoted_endpoint_selected_inside=r['quoted_endpoint_selected_inside'],
                quoted_endpoint_pool_covered=r['quoted_endpoint_pool_covered'])
    assert len(rows)==65
    for z in stats.values():
        assert sum(z['category_'+c] for c in ('selected_inside','covered_but_not_selected','absent_from_pool'))==z['total']
        assert z['category_selected_inside']==z['selected_inside']<=z['pool_covered']<=z['total']
    #173 has a separate, newly viewed documented interval. Never merge with65.
    supplementary=alignment('173/484_long',observations['173/484_long'],[8.32,8.39],
        {b['High'] for b in market['173']['bars'][:485]})
    save(dest/'reference65_score.json',dict(stats=stats,rows=rows,
        scope='65 existing development intervals; source-heldout current selector and current numeric pool at supplied clocks. Strict center membership only, not band/event semantic certification or automatic grading acceptance.',
        supplementary173=supplementary,unscored_cases=117,validation_band_cases=0))
    verify_sources(spec);print('pool breakdown',dict(stats),flush=True);print('supplementary173',supplementary,flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    for name in ('study','source','out'):parser.add_argument('--'+name,type=Path,required=True)
    run(**vars(parser.parse_args()))
