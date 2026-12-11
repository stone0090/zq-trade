"""Audit the actual frozen PT selector and event evidence, without retraining."""
import argparse
from collections import Counter,defaultdict
from pathlib import Path
import sys
import joblib
import numpy as np
from .audit import read,save
from .contracts import Context,digest
from .pt import measure,measure_target_event

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from v5_bound_excursion_replay import prepare
from v5_nested_pt_supervision import evidence
from v5_release_eligibility import facts
from v5_pressure_pairs import contains_price


def run(study,source,out):
    trial=study/'V5/连续性核验';dest=out/'PT分层';dest.mkdir(exist_ok=True)
    data=read(source/'读图行情.json');meta={m['n']:m for m in read(study/'manifest.json')}
    profiles=read(study/'learned-events.json');parents={r['n']:r for r in read(trial/'开发父窗监督.json')}
    ref=read(trial/'价带错因诊断/output.json')['rows']
    baseline=read(trial/'父结构独立退离与前置否决/单路全库行情推理.json')
    heads={p.stem.replace('-折外选价及分级',''):joblib.load(p) for p in
        (trial/'父结构独立退离与前置否决').glob('*-折外选价及分级.joblib')}
    rows=[];stats=defaultdict(Counter);verified=0
    for r in ref:
        n=r['n'];p=parents[n];ds=data[str(n)];context=Context.freeze(ds,p['at'],p['side'])
        assert digest(context.dataset)==p['sha']==r['prefix_sha'] and digest(ds)==meta[n]['sha']
        name=profiles[str(n)]['profile'];head=heads[name];assert meta[n]['cluster'] not in head['train_sources']
        record=dict(n=n,split=meta[n]['split'],cluster=meta[n]['cluster'],reference_band=r['explicit_price'],
                    at=p['at'],side=p['side'],input_sha=p['sha'],arms={})
        for arm,parent in [('machine_parent',None),('reference_parent',[p['start'],p['end']])]:
            pair=prepare(context.dataset,f"{p['at']}_{p['side']}",parent=parent,wick=True)
            if not pair:raise ValueError(f'Missing parent/candidate pair for {n}')
            opts,unit=pair;rank=head['selector'].predict([v['x'] for v in opts]);best=int(np.argmin(rank))
            highs={b['High'] for b in context.dataset['bars']}
            truth=[contains_price(v['center'],r['explicit_price'],highs) for v in opts]
            record['arms'][arm]=dict(candidate_count=len(opts),pool_contains=any(truth),selected=bool(truth[best]),
                center=float(opts[best]['center']),candidate_centers=[v['center'] for v in opts],
                selected_coords=opts[best]['coords'],unit=float(unit))
            stats[arm].update(total=1,pool=any(truth),selected=bool(truth[best]),missed_pool=not any(truth),
                              selection_error=any(truth) and not truth[best])
            if arm=='machine_parent':
                x=evidence(pair,head['selector'])+facts(context.dataset['bars'],p['side'])
                prob=float(head['grader'].predict_proba([x])[0,list(head['grader'].classes_).index('B')])
                b=baseline[str(n)]
                if (b['bar'],b['direction'])==(p['at'],p['side']) and 'prob' in b['pt_review']:
                    assert abs(prob-b['pt_review']['prob'])<1e-9;verified+=1
                record['legacy_pB']=prob
        parent=[p['start'],min(p['end'],p['at']-1)]
        record['reference_band_observation']=measure(Context.freeze(ds,p['at'],p['side'],parent),r['explicit_price']).facts
        rows.append(record)
    save(dest/'candidate_audit.json',dict(stats=stats,rows=rows,baseline_probability_checks=verified,
        caveat='65 quoted-band cases are all development. Reference-parent output is diagnostic. Center inside band does not certify endpoints or test count.'))
    events=read(trial/'PT测试位置回放.json')['rows'];event_stats=defaultdict(Counter);event_rows=[]
    for r in events:
        n=r['n'];p=parents[n];context=Context.freeze(data[str(n)],r['entry'],p['side'])
        assert digest(context.dataset)==r['prefix']
        measured=measure_target_event(context,[r['start'],r['end']],r['price'])
        assert measured['touch']==r['touch'] and measured['retreat']==r['retreat'] and measured['local_rejection']==r['local']
        for name,key in [('touch','touch'),('local_rejection','local_rejection')]:
            event_stats[name].update(total=1,correct=measured[key]==bool(r['label']))
        event_rows.append(dict(n=n,span=[r['start'],r['end']],label=r['label'],why=r['why'],measured=measured))
    save(dest/'event_audit.json',dict(stats=event_stats,rows=event_rows,
        caveat='33 supplied event spans with supplied bands: local rejection only, not automatic band location or independent-test semantics.'))
    print('candidate',dict(stats),'verified existing probabilities',verified);print('event',dict(event_stats))


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('study','source','out'):p.add_argument(arg,type=Path)
    run(**vars(p.parse_args()))
