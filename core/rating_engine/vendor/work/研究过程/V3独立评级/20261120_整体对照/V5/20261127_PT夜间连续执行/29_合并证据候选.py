"""Join independently verified event facts to the frozen ranking for offline evaluation."""
from collections import Counter,defaultdict
from importlib.util import module_from_spec,spec_from_file_location
from pathlib import Path
from unittest.mock import patch
import sys

ROOT=Path(__file__).resolve().parent


def load(mod,path):
    s=spec_from_file_location(mod,ROOT/path)
    m=module_from_spec(s)
    s.loader.exec_module(m)
    return m


order=load('ordering','10_排序单因素.py')
arrival=load('arrival','28_首次进带方向.py')
bench=order.bench
OUT=bench.FORENSICS
read,sha,save_once=bench.read,bench.sha,bench.save_once
from scripts.v3_benchmark.modular_v5.pt import normalize
import pt_horizontal_line as line

FREEZE=OUT/'PT结构试作候选封存.json'
SCORES=OUT/'PT结构试作开发与验证隔离'
CHANGES=('18_触价代表先核收盘.py','27_报价精度单因素.py','28_首次进带方向.py',
         '29_合并证据候选.py','10_排序单因素.py')


def events(rows,band,unit):
    band=arrival.precision.quote_band(band)
    return arrival.prove_rejection_approach(rows,band,unit)


def predict(context,mode):
    if mode=='actual_arrival':
        with patch.object(line,'tests',events):
            result=line.analyze(context)
    else:
        result=line.analyze(context)
    if result.status!='measured':
        return None,None
    res=order.ranking(order.considered(result.facts),result.facts,context)['launch_side']
    return res,res if res['eligible'] else None


def given_line(context,band,mode):
    from statistics import median
    a,b=context.parent
    side=context.side
    data=normalize(context.dataset['bars'][a:b+1],side)
    unit=max(float(median(x['High']-x['Low'] for x in data[-64:])),1e-8)
    signed=band if side=='long' else [-band[1],-band[0]]
    f=events if mode=='actual_arrival' else line.tests
    return [{**x,'peak':x['peak']+a,'away':x['away']+a,'contacts':[i+a for i in x['contacts']]}
            for x in f(data,signed,unit) if x['accepted']]


def run(role):
    sources={n:sha(ROOT/n) for n in CHANGES}
    supplement=OUT/'开发缺覆盖原注封存.json'
    config=dict(base_lock=sha(bench.LOCK),order_lock=sha(order.LOCK),sources=sources,
                extra_ref_sha=sha(supplement))
    if role=='development':
        save_once(FREEZE,config)
    else:
        assert role=='validation'
        assert read(FREEZE)==config
        assert read(SCORES/'development.json')['candidate_seal']==sha(FREEZE)
        assert read(OUT/'结构候选验收决议.json')['development_sha']==sha(SCORES/'development.json')
    rows,_=bench.configure(role)
    values=[(row,r,r['grade']!='C','initial') for row,r in rows]
    if role=='development':
        ds={x['id']:x for x in bench.scope.load_split(role)}
        truth={'三轮有证':True,'验证不足':False,'归属仍争议':None}
        values.extend((ds[r['id']],r,truth[r['structure_status']],'supplement')
                      for r in read(supplement)['explicit_readings'])
    totals=defaultdict(lambda:defaultdict(Counter))
    recorded=[]
    for raw,r,eligible,scope in values:
        context,_,_=bench.coordinate(raw,r,'reference_DL')
        output={}
        for mode in ('base_rank','actual_arrival'):
            nominate,selected=predict(context,mode)
            qualify=bool(selected)
            candidates_match=bench.inside(selected,r)
            anchors=given_line(context,r['bands'][0],mode)
            pairs,sets=bench.statistics(r.get('witness_sets',[]),r.get('pairs',[]),anchors)
            case=dict(chosen=selected and selected['center'],proposed=nominate and nominate['center'],
                      qualified=qualify,price_match=candidates_match,known_line_count=len(anchors))
            for key in ('all',scope,r['side'],r['grade']):
                totals[key][mode].update(n=1,expected_pass=eligible is True,expected_no=eligible is False,
                    line_hits=eligible is True and candidates_match,reject_hits=eligible is False and not qualify,
                    false_accepts=eligible is False and qualify,given_eligible=eligible is True and len(anchors)>=3,
                    given_rejected=eligible is False and len(anchors)<3,
                    given_false_accept=eligible is False and len(anchors)>=3,
                    pairs=len(pairs),paired_hit=sum(p['correct'] for p in pairs),
                    fully_supported=eligible is True and any(x['all_distinct'] for x in sets))
            output[mode]=case
        recorded.append(dict(id=r['id'],n=r['n'],side=r['side'],grade=r['grade'],eligible=eligible,
                              windows=r['parent'],ref_band=r['bands'],outcome=output))
    SCORES.mkdir(exist_ok=True)
    save_once(SCORES/(role+'.json'),dict(role=role,candidate_seal=sha(FREEZE),summary=totals,rows=recorded))
    for k,v in totals.items():
        print(k,{a:dict(b) for a,b in v.items()},flush=True)


if __name__=='__main__':
    run(sys.argv[1])

