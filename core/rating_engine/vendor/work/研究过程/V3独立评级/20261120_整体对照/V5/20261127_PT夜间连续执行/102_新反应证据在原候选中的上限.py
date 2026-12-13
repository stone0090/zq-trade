"""Bound what the verified new reaction facts can add to the existing price pool."""
from collections import Counter,defaultdict
from importlib.util import module_from_spec,spec_from_file_location
from pathlib import Path
from statistics import median
import sys

ROOT=Path(__file__).resolve().parent
spec=spec_from_file_location('prior_joint_bounds',ROOT/'96_参考窗下三轮与全登记的包络.py')
cap=module_from_spec(spec)
spec.loader.exec_module(cap)
b=cap.bench
from pt_full_body_departure import measure as measure_bodies
from scripts.v3_benchmark.modular_v5.pt import normalize

PROOF=b.FORENSICS/'pt_full_body_departure.py'


def trial(role):
    guard=cap.prior.extended.handoff.trial.windows.trial.guard
    guard.load_split(role)
    technical=(role+'-逐根实体退回验证.json')
    prep=b.read(b.FORENSICS/technical)
    assert prep['proof_policy']['module']==b.sha(PROOF)
    prior_file=b.FORENSICS/(role+'-参考窗候选两版具名上限.json')
    strict=b.read(prior_file)
    former={r['id']:r['result']['any_three_from_one_registered_group']['comparison'] for r in strict['cases']}
    extra=b.read(b.FORENSICS/(role+'-原注具名反应扩围验收.json'))
    names={r['id']:cap.normalized_groups(r['witness_sets']) for r in extra['rows']}
    rows,_=b.configure(role)
    totals=defaultdict(Counter)
    detail=[]
    for raw,r in rows:
        ident=r['id']
        expected=names.get(ident)
        if not expected:
            continue
        ctx=b.Context.freeze(raw['dataset'],r['at'],r['side'],r['parent'])
        assert b.digest(ctx.dataset)==r['prefix_sha']
        args=dict(market=ctx.dataset,at=ctx.at,direction=ctx.side,dl=dict(grade='S',span=r['parent']))
        original=cap.prior.nominate(args,include_candidates=True)
        candidates=original['candidate_pool']
        a,end=ctx.parent
        signed=normalize(ctx.dataset['bars'][a:end+1],ctx.side)
        sign=1 if ctx.side=='long' else -1
        unit=max(median(q['High']-q['Low'] for q in signed[-64:]),1e-10)
        old=former[ident]['pool_contains_price_and_named']
        another=[]
        for x in candidates:
            if not (x['current'] and x['box_edge'] and b.inside(x,r)):
                continue
            band=sorted(sign*p for p in x['band'])
            verified=measure_bodies(signed,band,unit)
            actual=[q for q in verified['standard'] if q['era']==verified['final_era']]
            if len(actual)<3 or not any(q['departure']=='confirmed_body_retreat' for q in actual):
                continue
            info=[dict(peak=q['peak']+a,contacts=[j+a for j in q['contacts']]) for q in actual]
            if cap.tests_match(info,expected):
                another.append(x['center'])
        improvement=not old and bool(another)
        for group in ('all',r['origin'],r['side'],r['grade']):
            totals[group].update(n=1,old_oracle=old,combined_oracle=bool(old or another),
                                 newly_possible=improvement)
        detail.append(dict(id=ident,side=r['side'],n=r['n'],prior_pool_can_hit=old,
                           new_admissible_prices=another,possible_gain=improvement))
    out=b.FORENSICS/(role+'-固定候选的新试价上限.json')
    b.save_once(out,dict(role=role,reference=b.sha(prior_file),event_support=b.sha(PROOF),
              code=b.sha(Path(__file__)),only_oracle=True,metrics=totals,rows=detail))
    print(role,dict(totals),flush=True)


if __name__=='__main__':
    trial(sys.argv[1])
