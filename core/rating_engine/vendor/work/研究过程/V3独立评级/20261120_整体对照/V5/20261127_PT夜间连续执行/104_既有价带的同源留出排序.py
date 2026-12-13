"""One price-ranking trial on the fixed pool and the independently proved market facts."""
from collections import Counter,defaultdict
from importlib.util import module_from_spec,spec_from_file_location
from math import log1p
from pathlib import Path
from statistics import median
import sys

ROOT=Path(__file__).resolve().parent


def local(name,file):
    spec=spec_from_file_location(name,ROOT/file)
    mod=module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


physical=local('joint_candidate_cap','102_新反应证据在原候选中的上限.py')
prior_model=local('historical_source_partition','24_同池来源隔离小排序.py')
b=physical.b
from pt_full_body_departure import measure as observe
from pt_witness_receipt import certify
from pt_module import measure as nominate,count_with_confirmed_arrivals
from scripts.v3_benchmark.modular_v5.pt import normalize
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

FEATURES=('completed_current_visits','real_center_contact_fraction','witness_back_high_low_ratio',
          'first_to_last_share','last_completed_age','median_quote_deviation','terminal_band_relation',
          'side_of_box_position','outside_occupancy')
OUT=b.FORENSICS/'来源隔离选线'
ADMITTED=OUT/'准入.json'


def candidate_fact(option,value,result,signed,scale,box,side):
    path=result['parent']
    a,z=path
    eval_at=value['at']
    real=signed[:z-a+1]
    edge=side*option['center']
    band=sorted(side*p for p in option['band'])
    contacts=observe(real,band,scale)
    active=[e for e in contacts['standard'] if e['era']==contacts['final_era']]
    high=band[1]
    terminal=signed[eval_at-a]
    last=signed[z-a]['Close']
    terminal_relation=int(terminal['Open']<=high<terminal['Close']) if eval_at>z else 0
    nominal,detail=count_with_confirmed_arrivals(value['market']['bars'],a,z,
                       eval_at,value['direction'],option,option['eligible'])
    new=(option['current'] and option['box_edge'] and len(active)>=3 and
         any(g['departure']=='confirmed_body_retreat' for g in active))
    if not nominal and not new:
        return None
    histories=[]
    if nominal:
        ready=certify(value,{**result,'line_candidate':option['center'],'gate':True,'evidence':option,
                            'eligibility_proof':detail})
        histories.append(ready['used_tests'])
    if new:
        histories.append([dict(peak=e['peak']+a,away=e['away']+a,
                               contacts=[i+a for i in e['contacts']]) for e in active])
    width=len(real)
    corpus=active if active else []
    true_touches=sum(any(real[i]['Low']<=edge<=real[i]['High'] for i in e['contacts']) for e in corpus)
    median_pullback=median(max(real[e['peak']]['High']-real[e['away']]['Close'],0)/scale
                            for e in corpus) if corpus else 0.
    quote_diff=median(abs(real[e['peak']]['High']-edge)/scale for e in corpus) if corpus else 3.
    spread=(corpus[-1]['peak']-corpus[0]['peak'])/width if corpus else 0.
    stale=(width-1-corpus[-1]['away'])/width if corpus else 1.
    box_pos=(edge-float(box))/scale
    point=(log1p(len(corpus)),true_touches/max(1,len(corpus)),log1p(median_pullback),spread,stale,
           log1p(quote_diff),float(terminal_relation),np.sign(box_pos)*log1p(abs(box_pos)),option['occupancy'])
    assert all(np.isfinite(v) for v in point)
    return dict(center=option['center'],band=option['band'],exact_qualified=nominal,alternate_new_proof=new,
                physical_three=len(corpus)>=3,reference_free_features=list(map(float,point)),
                epoch_last_away=active[-1]['away']+a if active else None,
                histories=histories,active_exact_center_visits=true_touches)


def state(value):
    result=nominate(value,include_candidates=True)
    current=certify(value,result)
    if not result.get('candidate_pool'):
        return current,[]
    a,z=result['parent']
    field='long' if value['direction']=='long' else 'short'
    sign=1 if field=='long' else -1
    bars=normalize(value['market']['bars'][a:value['at']+1],field)
    scale=max(median(t['High']-t['Low'] for t in bars[max(0,z-a-63):z-a+1]),1e-10)
    box=float(np.quantile([q['High'] for q in bars[:z-a+1]],.95))
    opportunities=[]
    for q in result['candidate_pool']:
        if not q['current'] or not q['box_edge']:
            continue
        result_q=candidate_fact(q,value,result,bars,scale,box,sign)
        if result_q is not None:
            opportunities.append(result_q)
    return current,opportunities


def market_examples(role):
    gate=physical.cap.prior.extended.handoff.trial.windows.trial.guard
    source={r['id']:r for r in gate.load_split(role)}
    registry,_=b.configure(role)
    records=[(r,ref,ref['grade']!='C','initial') for r,ref in registry]
    if role=='development':
        ref_file=OUT.parent/'开发缺覆盖原注封存.json'
        expectation={'三轮有证':True,'验证不足':False,'归属仍争议':None}
        for r in b.read(ref_file)['explicit_readings']:
            records.append((source[r['id']],r,expectation[r['structure_status']],'supplement'))
    evidence=OUT.parent/(role+'-原注具名反应扩围验收.json')
    known={r['id']:physical.cap.normalized_groups(r['witness_sets']) for r in b.read(evidence)['rows']}
    for raw,r,yes,where in records:
        m=raw['dataset']
        args=dict(market=m,at=r['at'],direction=r['side'],dl=dict(grade='S',span=r['parent']))
        current,opts=state(args)
        ident=r['id']
        pts=known.get(ident,[])
        ref_key=r['id']
        by=dict(id=ref_key,group=raw['cluster'],symbol=m['symbol'],market=m['market'],
                source=raw['origin'],cohort=where,index=r.get('n'),side=r['side'],truth=yes,
                grade=r['grade'],nominated=current,named=bool(pts),options=opts)
        for opt in opts:
            opt['price_match']=yes is True and b.inside(opt,r)
            opt['joint_match']=opt['price_match'] and any(physical.cap.tests_match(q,pts) for q in opt['histories'])
        by['prior_price']=yes is True and current['qualifies'] and b.inside(current['nomination'],r)
        by['prior_joint']=by['prior_price'] and physical.cap.tests_match(current['used_tests'],pts)
        yield by


def fit(train):
    eligible=[]
    for r in train:
        if not r['named']:
            continue
        truth=[o['reference_free_features'] for o in r['options'] if o['joint_match']]
        outside=[o['reference_free_features'] for o in r['options'] if not o['joint_match']]
        if truth and outside:
            eligible.append((r,np.asarray(truth),np.asarray(outside)))
    source_frequency=Counter(r['group'] for r,_,_ in eligible)
    rows=[];labels=[];weights=[]
    for raw,positive,negative in eligible:
        delta=(positive[:,None,:]-negative[None,:,:]).reshape(-1,len(FEATURES))
        n=len(delta)
        rows.extend([delta,-delta])
        labels.extend([1]*n+[0]*n)
        weights.extend([.5/(n*source_frequency[raw['group']])]*(2*n))
    assert eligible
    model=make_pipeline(StandardScaler(),LogisticRegression(C=1.0,max_iter=400,tol=1e-9,fit_intercept=False))
    model.fit(np.concatenate(rows),labels,logisticregression__sample_weight=weights)
    return model


def assess(model,row):
    original=row['nominated']
    options=row['options']
    if options:
        matrix=[q['reference_free_features'] for q in options]
        probability=model.decision_function(matrix)
        proposed=options[int(np.argmax(probability))]
    else:
        proposed=None
    current_point=original['nomination']
    center=current_point['center'] if current_point else None
    current=next((a for a in options if a['center']==center),None)
    variants={
        'unrestricted_rank':proposed,
        'only_when_prior_is_unqualified':proposed if not original['qualifies'] else None,
        'only_when_prior_lacks_three_current_reactions':(
            proposed if not (current and current['physical_three']) and proposed and proposed['physical_three'] else None),
    }
    out={}
    for name,alt in variants.items():
        added=alt is not None and alt['center']!=center
        valid=bool(original['qualifies'] or alt)
        out[name]=dict(changed=added,qualified=valid,
            price_match=alt['price_match'] if alt is not None else row['prior_price'],
            joint_match=alt['joint_match'] if alt is not None else row['prior_joint'],
            center=alt['center'] if alt is not None else center)
    return out


def evaluate(rows):
    groups=prior_model.leakage_groups(rows)
    assert len(set(groups))>=5
    totals=defaultdict(lambda:defaultdict(Counter))
    out=[]
    for i,(train,test) in enumerate(GroupKFold(n_splits=5).split(rows,groups=groups)):
        assert not {groups[k] for k in train}&{groups[k] for k in test}
        estimator=fit([rows[j] for j in train])
        for j in test:
            row=rows[j]
            results=assess(estimator,row)
            out.append(dict(group=groups[j],fold=i,id=row['id'],prior_hits=row['prior_price'],
                            prior_joint=row['prior_joint'],verdicts=results))
            for name,o in results.items():
                for scope in ('all',row['cohort'],row['source'],row['side'],str(i)):
                    p=totals[scope][name]
                    p.update(n=1,positive=row['truth'] is True,negative=row['truth'] is False,changed=o['changed'],
                        base_price=row['prior_price'],new_price=o['price_match'],
                        price_gained=o['price_match'] and not row['prior_price'],
                        price_lost=row['prior_price'] and not o['price_match'],
                        base_joint=row['prior_joint'],new_joint=o['joint_match'],
                        joint_gained=o['joint_match'] and not row['prior_joint'],
                        joint_lost=row['prior_joint'] and not o['joint_match'],
                        new_false=row['truth'] is False and o['qualified'] and not row['nominated']['qualifies'])
    assert len(out)==len(rows)
    return totals,out


def run():
    OUT.mkdir(exist_ok=True)
    scope=physical.cap.prior.extended.handoff.trial.windows.trial.guard
    scope.load_split('development')
    files=[Path(__file__),b.FORENSICS/'pt_full_body_departure.py',b.FORENSICS/'pt_module.py',
           b.FORENSICS/'development-参考窗候选两版具名上限.json',b.FORENSICS/'逐根实体退回验证准入.json']
    policy=dict(sha={p.name:b.sha(p) for p in files},features=FEATURES,
         split='5 source and instrument-blocked leave-out folds; validation excluded from training and scoring here',
         criteria='positive gain and no price, exact episode or explicit negative regressions')
    b.save_once(OUT/'训练试验封存.json',policy)
    rows=list(market_examples('development'))
    b.save_once(OUT/'开发固定候选和物理事实.json',
                dict(samples=rows,policy=b.sha(OUT/'训练试验封存.json')))
    scores,results=evaluate(rows)
    target=OUT/'开发同源留出结果.json'
    b.save_once(target,dict(policy=b.sha(OUT/'训练试验封存.json'),metrics=scores,examples=results))
    for k,q in scores['all'].items():
        print(k,dict(q),flush=True)
    passing=[k for k,q in scores['all'].items() if q['joint_gained'] and not (
                 q['joint_lost'] or q['price_lost'] or q['new_false'])]
    if passing:
        b.save_once(ADMITTED,dict(allowed=passing,dev=b.sha(target),policy=b.sha(OUT/'训练试验封存.json')))
    print('admitted',passing,flush=True)


if __name__=='__main__':
    run()
