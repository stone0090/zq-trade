"""Evaluate PT object placement, component eligibility, and witness ownership."""
from core.rating_engine.paths import REPO_ROOT
from collections import Counter, defaultdict
from dataclasses import replace
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import argparse
import json
import sys

ROOT = Path(__file__).resolve().parent
FORENSICS = ROOT/'PT技术验证'
REPO = REPO_ROOT

sys.path[:0] = [str(REPO), str(REPO/'scripts/v3_benchmark'), str(FORENSICS)]


def load(name,file):
    spec = spec_from_file_location(name,file)
    mod = module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ref = load('bound_reference',ROOT/'08_登记PT参考.py')
scope = ref.scope
Context, digest, sha, read, save_once = scope.Context, scope.digest, scope.sha, scope.read, scope.save_once
from core.teacher_v3_structure import select_structure as market_parent
from pt_horizontal_line import analyze
from scripts.v3_benchmark.modular_v5.pt_episodes import measure as measure_at_ref_band

METHODS = ('legacy_nomination','shared_nomination')
PT_MODULE = FORENSICS/'pt_horizontal_line.py'
BENCHMARK = Path(__file__).resolve()
REFERENCE_SEAL = FORENSICS/'参考证据封存.json'
LOCK = FORENSICS/'首轮候选与计分锁.json'


def lock_contents():
    shared_files = [PT_MODULE,BENCHMARK,REFERENCE_SEAL, REPO/'core/teacher_v3_structure.py']
    modules = REPO/'scripts/v3_benchmark/modular_v5'
    shared_files.extend(modules/f'{name}.py' for name in ('pt','pt_pool','contracts','pt_episodes'))
    return dict(files={str(path):sha(path) for path in shared_files},
                policy='同窗口同反应与排序；共享提名在旧提名上只追加价格；命中为中心在参考价带内')


def configure(role):
    if role=='development':
        save_once(LOCK,lock_contents())
    assert read(LOCK)==lock_contents()
    reference_seal = read(REFERENCE_SEAL)
    source = FORENSICS/(role+'-参考.json')
    assert reference_seal['files'][source.name] == sha(source)
    markets = {r['id']:r for r in scope.load_split(role)}
    document = read(source)
    return [(markets[r['id']],r) for r in document['cases']],document['excluded']


def aligns(prediction,ref):
    return (prediction['bar'],prediction['direction'],prediction['entry_sha']) == (
        ref['at'],ref['side'],ref['prefix_sha'])


def coordinate(row,r,arm):
    market = row['dataset']
    if arm=='reference_DL':
        ctx = Context.freeze(market,r['at'],r['side'],r['parent'])
        assert digest(ctx.dataset)==r['prefix_sha']
        return ctx,True,None
    p = row['published']
    aligned = aligns(p,r)
    if arm=='machine_clock_DL':
        at,side = p['bar'],p['direction']
        if p['grades']['dl']!='S':
            return None,aligned,'published DL blocked'
    else:
        at,side = r['at'],r['side']
    prefix = Context.freeze(market,at,side)
    market_sha = digest(prefix.dataset)
    if arm=='machine_clock_DL':
        assert market_sha==p['entry_sha']
    structure = market_parent({'dataset':prefix.dataset,'sha256':market_sha},side)
    parent = structure['main']
    return Context.freeze(market,at,side,parent),aligned,None


def owner_index(events):
    index = {}
    for j,event in enumerate(events):
        for k in event['contacts']:
            if k in index:
                raise ValueError('Two accepted episodes share the same candle')
            index[k] = j
    return index


def statistics(witnesses,pairs,events):
    owners = owner_index(events)
    pairs_result = []
    for p in pairs:
        a,b = owners.get(p['a']),owners.get(p['b'])
        present = a is not None and b is not None
        pairs_result.append(dict(**p,present=present,correct=present and (a!=b)==p['separate']))
    alternatives = []
    for pts in witnesses:
        values = [owners.get(k) for k in pts]
        alternatives.append(dict(witnesses=pts,present=sum(v is not None for v in values),
                                 all_distinct=None not in values and len(set(values))==len(values)))
    return pairs_result,alternatives


def inside(c,r):
    if c is None:
        return False
    return any(lo-max(abs(hi),1)*2e-7<=c['center']<=hi+max(abs(hi),1)*2e-7 for lo,hi in r['bands'])


def compare(arm,ctx,aligned,reason,r):
    if ctx is None:
        return dict(parent=None, status='blocked', why=reason, methods={}, aligned=aligned)
    z = analyze(ctx)
    if z.status!='measured':
        return dict(parent=ctx.parent,status=z.status,why=z.facts['reason'],methods={},aligned=aligned)
    result = dict(parent=ctx.parent,status=z.status,methods={},aligned=aligned)
    fixed_aligned = arm!='machine_clock_DL' or aligned
    if fixed_aligned:
        fixed = measure_at_ref_band(ctx,r['bands'][0])
        events = [e for e in fixed.facts.get('events',[]) if e['accepted']]
        pair, triplet = statistics(r['witness_sets'],r['pairs'],events)
        result['given_line'] = dict(band=r['bands'][0],completed=len(events),pair=pair,
                                    witness_sets=triplet,first_epochs=events)
    for label in METHODS:
        raw = z.facts[label]
        chosen, top = raw['selected'],raw['candidate']
        accepted = chosen['accepted'] if chosen else []
        pair,triplets = statistics(r['witness_sets'],r['pairs'],accepted if fixed_aligned else [])
        eligible_hits = [i for i in raw['pool'] if i['eligible'] and inside(i,r)]
        any_hypothesis = any(inside(i,r) for i in raw['pool'])
        good_line = fixed_aligned and inside(chosen,r)
        recognizes = (r['grade']=='C' and chosen is None and fixed_aligned) or (r['grade']!='C' and good_line)
        result['methods'][label] = dict(
            pool_size=len(raw['pool']), raw_hypothesis=fixed_aligned and any_hypothesis,
            eligible_hypothesis=fixed_aligned and bool(eligible_hits),
            best_matching_eligible=eligible_hits[0] if eligible_hits else None,
            eligible=chosen is not None, nominated_correct=fixed_aligned and inside(top,r),
            chosen_correct=good_line, object_correct=bool(recognizes),top=top,
            pair=pair,witness_sets=triplets)
    return result


def accumulate(t,r,out):
    positive=r['grade']!='C'
    for arm,value in out.items():
        vals = t[arm]
        vals.update(n=1, measured=value['status']=='measured',aligned=value['aligned'],
                    positive=positive,negative=not positive)
        given = value.get('given_line')
        if given and positive:
            pairs = given['pair']
            witnesses = given['witness_sets']
            vals.update(given_line_pairs=len(pairs),given_line_pairs_hit=sum(x['correct'] for x in pairs),
                        given_line_examples_with_3=bool(witnesses),
                        given_line_all_witnesses=any(w['all_distinct'] for w in witnesses),
                        given_line_at_least_3=given['completed']>=3)
        for methods in METHODS:
            obj = value['methods'].get(methods)
            pref=methods+'/'
            vals.update({pref+'denominator':1})
            if not obj:
                # DL blocking cannot be counted as a PT rejection success.
                continue
            if positive:
                vals.update({pref+'nominated_in_band':obj['nominated_correct'],
                             pref+'pool':obj['raw_hypothesis'],pref+'eligible_pool':obj['eligible_hypothesis'],
                             pref+'selected':obj['chosen_correct'],
                             pref+'selected_pair_count':len(obj['pair']),
                             pref+'selected_pair_correct':sum(x['correct'] for x in obj['pair']),
                             pref+'joint_selected_and_witness':obj['chosen_correct'] and
                                                        any(w['all_distinct'] for w in obj['witness_sets'])})
            else:
                vals.update({pref+'true_rejection':obj['object_correct'], pref+'false_accept':obj['eligible']})
            vals.update({pref+'hits':obj['object_correct'], pref+'any_pass':obj['eligible']})


def verify_invariances(row,r):
    """Reflect the OHLC and invert the side, and check arbitrary symbol changes."""
    market=row['dataset']
    side=r['side']
    ctx=Context.freeze(market,r['at'],side,r['parent'])
    output=analyze(ctx).facts
    dummy={**ctx.dataset,'symbol':'_TEST_RENAMED_'}
    assert analyze(Context.freeze(dummy,r['at'],side,r['parent'])).facts==output
    other='short' if side=='long' else 'long'
    mirrored=[{**b,'Open':-b['Open'],'High':-b['Low'],'Low':-b['High'],'Close':-b['Close']}
              for b in ctx.dataset['bars']]
    inverse=analyze(Context.freeze({**ctx.dataset,'bars':mirrored},r['at'],other,r['parent'])).facts
    for label in METHODS:
        arm=output[label]
        inverse_arm=inverse[label]
        assert arm['candidate']['center']==-inverse_arm['candidate']['center']
        assert len(arm['pool'])==len(inverse_arm['pool'])
        for a,b in zip(arm['pool'],inverse_arm['pool']):
            assert a['center']==-b['center'] and a['band']==[-v for v in b['band'][::-1]]
            assert a['accepted']==b['accepted'] and a['eligible']==b['eligible']
    return True


def benchmark(role):
    cases,excluded = configure(role)
    totals=defaultdict(lambda:defaultdict(Counter))
    receipts=[]
    arms=('reference_DL','machine_parent_same_clock','machine_clock_DL')
    for i,(row,r) in enumerate(cases):
        out={}
        for arm in arms:
            ctx, aligned, error = coordinate(row,r,arm)
            out[arm]=compare(arm,ctx,aligned,error,r)
        for dimension in ('all',r['origin'],r['side'],r['grade'],f"{r['origin']}/{r['side']}"):
            accumulate(totals[dimension],r,out)
        if role=='development' and (i<4 or (r['origin']=='promoted_50' and i%4==0)):
            verify_invariances(row,r)
        receipts.append(dict(id=r['id'],n=r['n'],symbol=row['dataset']['symbol'],
                             origin=r['origin'],grade=r['grade'],reference=r,results=out))
    value=dict(role=role,lock_sha=sha(LOCK),n=len(receipts),excluded=excluded,summary=totals,cases=receipts)
    save_once(FORENSICS/(role+'-首轮选线试验.json'),value)
    print(json.dumps(totals['all'],ensure_ascii=False,indent=2),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('role',choices=('development','validation'))
    benchmark(p.parse_args().role)

