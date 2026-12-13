"""Enumerate all price cells of the closed-body PT evidence without reading a reference price."""
from collections import Counter,defaultdict
from importlib.util import module_from_spec,spec_from_file_location
from math import isfinite
from pathlib import Path
from statistics import median
import sys

ROOT=Path(__file__).resolve().parent
spec=spec_from_file_location('proved_price_family_benchmark',ROOT/'111_首选价带偏差与反应归属分开.py')
trial=module_from_spec(spec)
spec.loader.exec_module(trial)
b=trial.b
from pt_full_body_departure import measure
from scripts.v3_benchmark.modular_v5.pt import normalize
import numpy as np

OUT=b.FORENSICS/'真实试价可行价区'
CUT_CHECKS=(.35,.72)


def critical_prices(rows,unit):
    o,h,l,c=np.asarray([[r[k] for k in ('Open','High','Low','Close')] for r in rows]).T
    half=.5*unit
    eps=max(unit*1e-8,1e-12)
    floor=float(np.quantile(h,.85))-unit
    ceiling=float(max(h))
    if floor>ceiling:
        return [],eps
    prices=np.concatenate((
        [floor,ceiling],h+half+eps,l-half-eps,
        o-half-eps,o+half+eps,c-half-eps,
        h+half+.5*unit-eps,c+2*unit-eps,
        (o+c)/2-half-eps,
    ))
    result=np.unique(prices[(prices>=floor)&(prices<=ceiling)]).tolist()
    return result,eps


def certificate(rows,p,unit,eps):
    half=.5*unit
    band=(p-half,p+half)
    hi=band[1]
    if sum((x['Open']+x['Close'])/2>hi+eps for x in rows)/len(rows)>.30:
        return ()
    if all(t['Low']>hi+eps for t in rows[-3:]):
        return ()
    evidence=measure(rows,band,unit)
    active=[x for x in evidence['standard'] if x['era']==evidence['final_era']]
    if len(active)<3:
        return ()
    return tuple((x['peak'],x['away'],tuple(x['contacts'])) for x in active)


def mine(market,at,side,structure):
    if structure is None:
        return dict(status='no_passed_DL_window',cells=[])
    a,z=structure
    if z-a+1<90:
        return dict(status='window_below90',structure=structure,cells=[])
    ctx=b.Context.freeze(market,at,side,structure)
    assert ctx.at==at and list(ctx.parent)==structure
    rows=normalize(ctx.dataset['bars'][a:z+1],side)
    unit=max(median(x['High']-x['Low'] for x in rows[-64:]),1e-10)
    borders,eps=critical_prices(rows,unit)
    sign=1 if side=='long' else -1
    assert all(isfinite(p) for p in borders)
    result=[]
    reject=0
    signatures={}
    def store(left,right,rhs):
        sig=signatures.get(rhs)
        if sig is None:
            sig=len(signatures)
            signatures[rhs]=sig
        first,last=sorted((left*sign,right*sign))
        result.append((first,last,sig))
    for i,(left,right) in enumerate(zip(borders,borders[1:])):
        middle=left+(right-left)/2
        if not left<middle<right:
            continue
        hit=certificate(rows,middle,unit,eps)
        if i%11==0:
            z=[certificate(rows,left+(right-left)*u,unit,eps) for u in CUT_CHECKS]
            reject+=any(other!=hit for other in z)
        if hit:
            store(left,right,hit)
    for boundary in borders:
        wanted=certificate(rows,boundary,unit,eps)
        if wanted:
            store(boundary,boundary,wanted)
    fits={k:[[int(p+a),int(z+a),[int(h+a) for h in points]] for p,z,points in trip]
          for trip,k in signatures.items()}
    return dict(status='enumerated',structure=structure,unit=unit,cells=result,contacts=fits,
                geometric_partition_checks_agreed=reject==0,mismatching_interior_probes=reject,
                critical_prices=len(borders),prefix_sha=b.digest(ctx.dataset))


def inputs(role):
    cohort,_=b.configure(role)
    archive=trial.core.handoff.archive/role
    pinned=b.read(archive/'几何候选封存.json')
    guard=trial.core.handoff.trial.windows.trial.guard
    guard.load_split(role)
    for raw,r in cohort:
        p=raw['published']
        dst=archive/(r['id']+'.json')
        assert pinned['files'][r['id']]==b.sha(dst)
        range_=next((c['window'] for c in b.read(dst)['options'] if 'official' in c['families']),None)
        yield raw,r,(p['bar'],p['direction'],range_ if p['grades']['dl']=='S' else None)
    return


def collect(role):
    work=OUT/role
    work.mkdir(exist_ok=True,parents=True)
    notes={}
    for i,(raw,r,original) in enumerate(inputs(role),1):
        ident=r['id']
        disk=work/(ident+'.json')
        if not disk.exists():
            ds=raw['dataset']
            q={'given_DL':mine(ds,r['at'],r['side'],r['parent']),
               'official_DL':mine(ds,*original)}
            assert q['given_DL']['prefix_sha']==r['prefix_sha']
            if q['official_DL']['status']=='enumerated':
                assert q['official_DL']['prefix_sha']==raw['published']['entry_sha']
            b.save_once(disk,dict(input=b.digest(ds),contexts=q))
        notes[ident]=b.sha(disk)
        if i%15==0:
            print(role,'price domains measured',i,flush=True)
    b.save_once(work/'可见区间封存.json',dict(fixed_evidence=b.sha(b.FORENSICS/'pt_full_body_departure.py'),
        path=b.sha(Path(__file__)),n=len(notes),files=notes,
        reference_price_and_grade_never_used_in_construction=True))
    print(role,len(notes),'numeric envelopes sealed',flush=True)


def score(role):
    stored=OUT/role
    release=b.read(stored/'可见区间封存.json')
    assert release['path']==b.sha(Path(__file__))
    reference_file=b.FORENSICS/(role+'-原注具名反应扩围验收.json')
    ref=b.read(reference_file)
    named={r['id']:trial.cap.normalized_groups(r['witness_sets']) for r in ref['rows']}
    tally=defaultdict(lambda:defaultdict(Counter))
    for raw,r,point in inputs(role):
        f=stored/(r['id']+'.json')
        assert b.sha(f)==release['files'][r['id']]
        note=b.read(f)
        assert note['input']==b.digest(raw['dataset'])
        registered=named.get(r['id'])
        case_true=r['grade']!='C'
        for arm,context in note['contexts'].items():
            same=arm=='given_DL' or (point[0],point[1],raw['published']['entry_sha'])==(r['at'],r['side'],r['prefix_sha'])
            allowed=[]
            any_name=False
            if same:
                groups=context.get('contacts',{})
                tag={int(k):trial.cap.tests_match(
                         [dict(contacts=v[2],peak=v[0]) for v in p],registered) if registered else False
                     for k,p in groups.items()}
                tol=max(abs(r['bands'][0][1]),1)*2e-7
                for low,high,sig in context['cells']:
                    overlaps_ref=any(a-tol<=low<=z+tol if low==high else max(a-tol,low)<min(z+tol,high)
                                     for a,z in r['bands'])
                    if overlaps_ref:
                        allowed.append(sig)
                        any_name=any_name or tag[sig]
            for source in ('all',r['origin'],r['side'],r['grade']):
                s=tally[source][arm]
                s.update(n=1,positive=case_true,negative=not case_true,named=bool(registered),
                    no_quality_scope=context['status']!='enumerated',wrong_anchor=not same,
                    samples_with_any_physical_range=bool(context['cells']),
                    admissible_price_in_reference=case_true and bool(allowed),
                    admissible_exact_price_and_names=case_true and bool(any_name),
                    named_refuses_all_exact_prices=case_true and bool(registered) and not any_name,
                    probe_disagreements=context.get('mismatching_interior_probes',0))
    path=OUT/(role+'-可见价区上限计分.json')
    b.save_once(path,dict(role=role,scope=b.sha(stored/'可见区间封存.json'),truth=b.sha(reference_file),
        metrics=tally,only_upper_bounds=True,never_replaces_point_selection=True))
    for mode,k in tally['all'].items():
        print(role,mode,dict(k),flush=True)


if __name__=='__main__':
    {'collect':collect,'score':score}[sys.argv[1]](sys.argv[2])
