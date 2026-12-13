"""Measure fixed-pool joint reachability under a correct DL window."""
from collections import Counter,defaultdict
from importlib.util import module_from_spec,spec_from_file_location
from itertools import combinations
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parent
spec=spec_from_file_location('named_diagnostics',ROOT/'88_PT候选价与试价可达诊断.py')
prior=module_from_spec(spec)
spec.loader.exec_module(prior)
bench=prior.bench


def tests_match(candidates,witnesses):
    _,proofs=bench.statistics(witnesses,[],candidates)
    return any(p['all_distinct'] for p in proofs)


def normalized_groups(witnesses):
    return sorted(set(t for group in witnesses for t in combinations(sorted(group),3)))


def study(role):
    bench.scope.load_split(role)
    records,_=bench.configure(role)
    merged=bench.FORENSICS/(role+'-原注具名反应扩围验收.json')
    truth=bench.read(merged)
    by={r['id']:r for r in truth['rows']}
    totals=defaultdict(Counter)
    log=[]
    for raw,r in records:
        t=by.get(r['id'])
        if t is None:
            continue
        wanted=t['witness_sets']
        subsets=normalized_groups(wanted)
        args=dict(market=raw['dataset'],at=r['at'],direction=r['side'],dl=dict(grade='S',span=r['parent']))
        a,b=r['parent']
        original=prior.nominate(args,include_candidates=True)
        seen=prior.certify(args,original)
        both={}
        ctx=bench.Context.freeze(raw['dataset'],r['at'],r['side'],r['parent'])
        k=prior.extended.old.prior.given_line(ctx,r['bands'][0],'actual_arrival')
        pool=original['candidate_pool']
        correctly_proposed=[c for c in pool if bench.inside(c,r)]
        candidate_receipts=[]
        for c in correctly_proposed:
            gate,proof=prior.count_with_confirmed_arrivals(raw['dataset']['bars'],a,b,r['at'],r['side'],c,c['eligible'])
            if not gate:
                continue
            model=prior.certify(args,{**original,'gate':True,'evidence':c,'eligibility_proof':proof,
                                    'line_candidate':c['center']})
            if model['qualifies']:
                candidate_receipts.append((c['center'],model['used_tests']))
        selected_in_band=seen['qualifies'] and bench.inside(seen['nomination'],r)
        for tag,expected in (('all_registered',wanted),('any_three_from_one_registered_group',subsets)):
            alternatives=[price for price,v in candidate_receipts if tests_match(v,expected)]
            best=bool(alternatives)
            joint=bool(selected_in_band and tests_match(seen['used_tests'],expected))
            if joint:
                assert best
            trial=dict(n=1,exact_GT_price_has_named_group=tests_match(k,expected),chosen_correct_price=selected_in_band,
                 chosen_price_and_named=joint,pool_contains_price_and_named=best,
                 pool_contains_eligible_price=bool(candidate_receipts),
                 pool_nominates_price=bool(correctly_proposed),
                 rank_limit=best and not joint,episode_limit=not best and bool(candidate_receipts))
            both[tag]=dict(comparison=trial,admissible_prices=alternatives)
            for role_key in ('all',r['side'],r['origin'],t['source'],r['grade']):
                totals[role_key+'/'+tag].update(trial)
        log.append(dict(id=r['id'],n=r['n'],source=t['source'],side=r['side'],result=both))
    out=bench.FORENSICS/(role+'-参考窗候选两版具名上限.json')
    bench.save_once(out,dict(role=role,code=bench.sha(Path(__file__)),references=bench.sha(merged),
              scope=bench.sha(prior.extended.handoff.trial.windows.trial.guard.ACTIVE),
              stats=totals,cases=log,scoring_only=True))
    for name,tot in totals.items():
        if name.startswith(('all/','short/','promoted_50/')):
            print(role,name,dict(tot),flush=True)


if __name__=='__main__':
    study(sys.argv[1])
