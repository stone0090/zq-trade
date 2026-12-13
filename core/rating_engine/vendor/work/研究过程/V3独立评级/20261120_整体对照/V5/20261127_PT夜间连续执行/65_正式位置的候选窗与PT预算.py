"""Collect PT prices on pre-existing market-only parent alternatives at the released point."""
from collections import Counter,defaultdict
from importlib.util import module_from_spec,spec_from_file_location
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parent
def load(name,file):
    spec=spec_from_file_location(name,ROOT/file)
    module=module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

trial=load('same_qualification','53_已证进带归属单因素.py')
bench=trial.bench
OUT=bench.FORENSICS/'DL交接候选价带'
from pt_module import measure
from scripts.v3_benchmark.modular_v5.parent_market_pool import ParentMarketPool
from scripts.v3_benchmark.modular_v5.parent_recurrence import propose


def pool(ctx,published,record,state):
    if published['grades']['dl']!='S':
        return []
    base=record['selected_observed'] or record['selected']
    sets=defaultdict(set)
    if base:
        sets[tuple(map(int,base))].add('official')
    if ctx.at<100:
        return [dict(window=list(k),families=sorted(v)) for k,v in sets.items()]
    if record['raw']:
        sets[tuple(map(int,record['raw']))].add('legacy_raw')
    market=state.produce(ctx)
    for option in market.facts.get('candidates',[]):
        span=tuple(map(int,option['span']))
        if span[1]-span[0]+1>=90:
            sets[span].add('legacy_proposals')
    for option in propose(ctx.dataset['bars'],ctx.at,ctx.side,base):
        if option['origin']=='base':
            continue
        span=tuple(map(int,option['span']))
        if span[1]-span[0]+1>=90:
            sets[span].add('level_recurrence')
    return [dict(window=list(k),families=sorted(v)) for k,v in sorted(sets.items())]


def observed_window(ctx,published,option):
    window=option['window']
    response=measure(dict(market=ctx.dataset,at=ctx.at,direction=ctx.side,
                          dl=dict(grade=published['grades']['dl'],span=window)))
    assert response['input_sha']==published['entry_sha']
    q=response.get('eligibility_proof',{})
    e=response.get('evidence') or {}
    if response['line_candidate'] is not None:
        layout=dict(center=response['line_candidate'],band=e['band'],
                    gate=bool(response.get('gate')),
                    old_triples=[x['peak'] for x in e['accepted']],
                    current_triangles=q['supported_closed_visits_after_release'],
                    supported_visits=q['supported_closed_visits'],
                    originally_blocked=q['retracted_original_visits'])
    else:
        layout=None
    return dict(**option,status=response['status'],line=layout)


def collect(role):
    trial.guard.load_split(role)
    old=bench.FORENSICS/'正式显示价带的DL支点'/role
    source=bench.read(old/'封存.json')
    assert source['code']==bench.sha(ROOT/'30_现有DL支点回执.py')
    jobs,_=bench.configure(role)
    dest=OUT/role
    dest.mkdir(exist_ok=True,parents=True)
    pin=dest/'配置封存.json'
    policy=dict(code=bench.sha(Path(__file__)),input_scope=bench.sha(trial.guard.ACTIVE),
           prior_context=bench.sha(old/'封存.json'),proof=bench.sha(bench.FORENSICS/'pt_module.py'),
           reference_access='roster join only in collection; no reference geometry or label enters candidate generation')
    bench.save_once(pin,policy)
    files={}
    state=ParentMarketPool()
    for row,ref in jobs:
        ident=ref['id']
        f=old/(ident+'.json')
        assert bench.sha(f)==source['files'][ident]
        record=bench.read(f)
        market=row['dataset']
        assert record['full_input_sha']==bench.digest(market)
        p=row['published']
        ctx=bench.Context.freeze(market,p['bar'],p['direction'])
        assert bench.digest(ctx.dataset)==p['entry_sha']
        actual=next(q for q in record['points'] if (q['at'],q['side'],q['entry'])==(
             p['bar'],p['direction'],p['entry_sha']))
        target=dest/(ident+'.json')
        if not target.exists():
            proposals=pool(ctx,p,actual,state)
            readings=[observed_window(ctx,p,w) for w in proposals]
            item=dict(id=ident,market_sha=bench.digest(market),entry=p['entry_sha'],
                 at=p['bar'],side=p['direction'],dl=p['grades']['dl'],options=readings,
                 policy=bench.sha(pin))
            bench.save_once(target,item)
        item=bench.read(target)
        assert item['entry']==p['entry_sha'] and item['policy']==bench.sha(pin)
        assert item['market_sha']==bench.digest(market)
        files[ident]=bench.sha(target)
        if len(files)%12==0:
            print(role,len(files),'of',len(jobs),flush=True)
    bench.save_once(dest/'几何候选封存.json',dict(files=files,count=len(files),policy=bench.sha(pin)))
    print(role,len(files),'geometry records sealed',flush=True)


def summarize(role):
    trial.guard.load_split(role)
    dest=OUT/role
    joined=bench.read(dest/'几何候选封存.json')
    jobs,_=bench.configure(role)
    assert len(jobs)==joined['count']
    stats=defaultdict(Counter)
    scored=[]
    for _,ref in jobs:
        ident=ref['id']
        f=dest/(ident+'.json')
        assert joined['files'][ident]==bench.sha(f)
        s=bench.read(f)
        same=(s['at'],s['side'],s['entry'])==(ref['at'],ref['side'],ref['prefix_sha'])
        yes=ref['grade']!='C'
        original=[r for r in s['options'] if 'official' in r['families']]
        assert len(original)<=1
        active=[r for r in s['options'] if r['line'] and r['line']['gate']]
        nominal=sum(bool(r['line']) for r in s['options'])
        matches=[q for q in active if same and bench.inside(q['line'],ref)]
        base_ok=bool(same and original and original[0] in matches)
        upper=set(f for r in matches for f in r['families'])
        recovered=bool(not base_ok and matches)
        for k in ('all',ref['side'],ref['origin'],ref['grade']):
            v=stats[k]
            v.update(n=1,positive=yes,negative=not yes,alignment=same,
                active_proposals=len(active),measured_proposals=nominal,original_positive_hit=yes and base_ok,
                any_candidate_positive_hit=yes and bool(matches),additional_if_perfect_choice=yes and recovered,
                false_accept_on_original=not yes and same and bool(original and original[0] in active),
                false_accept_from_any_other=not yes and same and any(q not in original for q in active))
            for method in upper:
                v['oracle/'+method]+=yes
        scored.append(dict(n=ref['n'],id=ident,side=ref['side'],grade=ref['grade'],
             ready=s['dl']=='S',same_anchor=same,previous_hits=base_ok,
             possible_families=sorted(upper),possible_spans=[x['window'] for x in matches]))
    bench.save_once(OUT/(role+'-候选窗可达预算.json'),dict(split=role,collection=bench.sha(dest/'几何候选封存.json'),
              summary=stats,rows=scored))
    print(role,{k:dict(stats[k]) for k in ('all','long','short')},flush=True)


if __name__=='__main__':
    action,role=sys.argv[1:]
    {'collect':collect,'score':summarize}[action](role)
