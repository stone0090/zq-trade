"""Test a market-fact-only replacement for proven bad arrival attribution."""
from collections import Counter,defaultdict
from importlib.util import module_from_spec,spec_from_file_location
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parent

def load(name,source):
    spec=spec_from_file_location(name,ROOT/source)
    module=module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

stream=load('verified_stream','50_PT响应时序验证.py')
guard=load('second_scope','52_两批封存与研究范围复核.py')
bench=stream.bench
LOCK=bench.FORENSICS/'已证进带归属单因素封存.json'
DEV=bench.FORENSICS/'development-已证进带归属单因素.json'
DECISION=bench.FORENSICS/'已证进带归属验收准入.json'
from scripts.v3_benchmark.modular_v5.pt import normalize


def outcome(ctx,original,found):
    a,b=ctx.parent
    evidence=found['events']
    rejected_proven_approach=[set(k+a for k in e['contacts']) for e in evidence
                    if e['arrival']=='returning' or e['kind']=='established_outer_side']
    contradicted=[e['peak'] for e in original['accepted']
                  if any(set(e['contacts']) & conflicting for conflicting in rejected_proven_approach)]
    remaining=original['completed_count']-len(contradicted)
    keep=original['eligible'] and remaining>=3
    sign=1 if ctx.side=='long' else -1
    outer=max(sign*v for v in original['band'])
    t=normalize(ctx.dataset['bars'][ctx.at:ctx.at+1],ctx.side)[0]
    body_reaches=b<ctx.at and t['Open']<=outer<t['Close']
    first_visit=next((r for r in found['standard'] if r['first']==0),None)
    supported=found['standard']
    old_groups={e['peak'] for e in original['accepted']}
    measured_later={q['peak']+a for q in supported if q['first']>0}
    confirmed_boundary=bool(not original['eligible'] and original['current'] and original['box_edge'] and
        original['completed_count']==2 and first_visit is not None and
        len(supported)>=3 and old_groups<=measured_later and body_reaches)
    return keep,confirmed_boundary,dict(retracted=contradicted,remaining=remaining,
                later_witnesses=sorted(measured_later),boundary_witness=bool(first_visit),
                terminal_body_clears=body_reaches)


def records(role):
    guard.load_split(role)
    cases,_=bench.configure(role)
    values=[(row,r,r['grade']!='C','initial') for row,r in cases]
    if role=='development':
        add=bench.read(bench.FORENSICS/'开发缺覆盖原注封存.json')
        src={r['id']:r for r in guard.load_split(role)}
        status={'三轮有证':True,'验证不足':False,'归属仍争议':None}
        values.extend((src[r['id']],r,status[r['structure_status']],'supplement') for r in add['explicit_readings'])
    return values


def trial(role):
    config=dict(rule_code=bench.sha(Path(__file__)),same_object=bench.sha(bench.LOCK),
        stream_version=bench.sha(bench.FORENSICS/'pt_reaction_stream.py'),
        scope=bench.sha(guard.ACTIVE),
        validation_after_development='only with no lost exact positive and no new false acceptance')
    if role=='development':
        bench.save_once(LOCK,config)
    else:
        assert role=='validation' and bench.read(LOCK)==config
        accepted=bench.read(DECISION)
        assert accepted['development_sha']==bench.sha(DEV) and accepted['variant']=='proof_only'
    counters=defaultdict(lambda:defaultdict(Counter))
    reports=[]
    for row,r,yes,cohort in records(role):
        ctx,_,_=bench.coordinate(row,r,'reference_DL')
        v,c=stream.pick(ctx)
        _,proof=stream.local_scope(ctx,c['band'],v.facts['unit'])
        retain,allowed_new,facts=outcome(ctx,c,proof)
        choices=dict(fixed=c['eligible'],proven_false_arrival_veto=retain,
                     proof_only=retain or allowed_new)
        close=bench.inside(c,r)
        prior=c['eligible']
        for name,stage in choices.items():
            gain=stage and not prior
            loss=prior and not stage
            for group in ('all',cohort,r['side'],r['grade']):
                counters[group][name].update(n=1,positive=yes is True,negative=yes is False,
                    positive_hit=yes is True and stage and close, correct_reject=yes is False and not stage,
                    false_accept=yes is False and stage,
                    exact_positive_lost=yes is True and close and loss,
                    exact_positive_gained=yes is True and close and gain,
                    new_false_accept=yes is False and gain,
                    previous_false_accept_removed=yes is False and loss)
        reports.append(dict(n=r['n'],id=r['id'],side=r['side'],grade=r['grade'],expected=yes,
             center=c['center'],in_reference_band=close,decisions=choices,proof=facts))
    dest=bench.FORENSICS/(role+'-已证进带归属单因素.json')
    bench.save_once(dest,dict(phase=role,pin=bench.sha(LOCK),summary=counters,rows=reports))
    for key,v in counters.items():
        print(key,{name:dict(c) for name,c in v.items()},flush=True)


if __name__=='__main__':
    trial(sys.argv[1])
