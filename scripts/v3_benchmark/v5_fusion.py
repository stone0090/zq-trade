"""Frozen-input V5 experiments. Each legacy scorer sees only the selected prefix."""
import argparse
from collections import Counter, defaultdict
from contextlib import ExitStack
from pathlib import Path
import subprocess
import sys

import numpy as np
from scipy.signal import find_peaks
from sklearn.ensemble import ExtraTreesClassifier
from sklearn.feature_extraction import DictVectorizer
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import make_pipeline

from evaluate_v3_frozen import analyze, fingerprint, read, save, validate_input
from v3_candidate_replay import select_event
from v3_entry_benchmark import features
from v3_entry_events import DIMS, gated, measure_entry, measure_repeated_tests
from web.services.opportunity_horizon import LABELS


def geometry(bars, side):
    sign = -1 if side == 'short' else 1
    close = np.array([b['Close'] for b in bars]) * sign
    high = np.array([b['High' if sign == 1 else 'Low'] for b in bars]) * sign
    low = np.array([b['Low' if sign == 1 else 'High'] for b in bars]) * sign
    unit = max(np.median(high[-64:] - low[-64:]), 1e-8)
    result = {}
    for width in (18, 45, 90, 150):
        h, l, c = high[-width:], low[-width:], close[-width:]
        ceiling, floor = np.quantile(h, .9), np.quantile(l, .1)
        scale = max(unit, ceiling - floor)
        peaks, _ = find_peaks(h, prominence=unit, distance=3)
        valleys, _ = find_peaks(-l, prominence=unit, distance=3)
        result.update({f'{width}_'+key:float(value) for key,value in {
            'rise':(c[-1]-c[0])/scale, 'position':(c[-1]-floor)/scale,
            'resistance_visits':sum(abs(h[peaks]-ceiling)<unit),
            'support_visits':sum(abs(l[valleys]-floor)<unit),
            'pullback':(max(h)-c[-1])/scale, 'range':scale/unit,
            'tail_width':(max(h[-6:])-min(l[-6:]))/scale,
            'move_efficiency':abs(c[-1]-c[0])/max(sum(abs(np.diff(c))),unit)
        }.items()})
    return result


def legacy_prediction(worker, snapshot):
    import json
    worker.stdin.write(json.dumps(snapshot)+'\n')
    worker.stdin.flush()
    line = worker.stdout.readline()
    if not line:
        raise RuntimeError('Legacy scorer stopped before responding')
    result = json.loads(line)
    if result.get('error'):
        raise ValueError(result['error'])
    return result


def observations(snapshot, side, workers):
    bars = validate_input(snapshot)['bars']
    current = analyze(snapshot, side)
    direction = current['direction']
    row = dict(v3_direction=direction)
    for name, worker in workers.items():
        result = legacy_prediction(worker, snapshot)
        row[name+'_horizon'] = result['horizon']
        row.update({name+'_'+d: str(v) for d,v in result['grades'].items()})
    row.update({'v3_'+k:str(v) for k,v in current['grades'].items()})
    for direction_name in ((direction,) if direction in ('long','short') else ('long','short')):
        geom = geometry(bars,direction_name)
        f,_ = features(bars,direction_name,current['structure']['main'])
        f.update(measure_entry(bars,direction_name))
        f.update(measure_repeated_tests(bars,direction_name))
        feature_prefix = 'shape_' if direction in ('long','short') else direction_name+'_shape_'
        row.update({feature_prefix+k:float(v) for k,v in {**geom,**f}.items()})
    return row


def prepare(source, study, target, engine):
    datasets = read(source/'读图行情.json')
    cells = read(study/'full-visits-cells.json')
    queries = defaultdict(set)
    for c in cells:
        queries[c['n']].add((c['at'],c['side']))
    with ExitStack() as stack:
        workers = {}
        for name, root in [('V1',engine/'scan_engine_v1'),('V2',engine)]:
            proc = subprocess.Popen([sys.executable,'-I',str(engine/'scripts/version_score.py'),str(root),name],
                                    text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE)
            stack.callback(proc.wait)
            stack.callback(proc.stdin.close)
            workers[name] = proc
        for case in read(study/'manifest.json'):
            n = case['n']
            path = target/'features'/f'{n:03}.json'
            if path.exists():
                continue
            ds = validate_input(dict(dataset=datasets[str(n)],sha256=case['sha']))
            bars = ds['bars']
            last = len(bars)-1
            at,side,edge,width = select_event(bars)
            points = queries[n] | {(last,'auto'),(at,side)}
            data = {}
            for i,s in sorted(points):
                prefix = bars[:i+1]
                sub = {**ds,'bars':prefix,'cutoff':prefix[-1]['time']}
                snap = dict(dataset=sub,sha256=fingerprint(sub))
                data[f'{i}_{s}'] = dict(sha=snap['sha256'],x=observations(snap,s,workers))
            auto = dict(hours_since=last-at)
            if width:
                auto['distance'] = (bars[-1]['Close']-edge)*(1 if side=='long' else -1)/width
            save(path,dict(input_sha=case['sha'],entries=data,last=f'{last}_auto',located=f'{at}_{side}',auto=auto))


def forest():
    return make_pipeline(DictVectorizer(sparse=False),ExtraTreesClassifier(
        n_estimators=160, max_depth=8, min_samples_leaf=2,random_state=711,n_jobs=1))


def fit_outputs(train, test, targets, label_key):
    # Each dimension uses only the cases in which it has an explicit reference.
    outputs = [{} for _ in test]
    for d in targets:
        used = [r for r in train if d in r[label_key]]
        if not used: continue
        model = forest().fit([r['x'] for r in used],[r[label_key][d] for r in used])
        values = model.predict([r['x'] for r in test])
        for row,value in zip(outputs,values):
            row[d]=str(value)
    return outputs


def evaluate(study, target, use_vision=False):
    manifest = read(study/'manifest.json')
    cells = read(study/'full-visits-cells.json')
    inputs = {c['n']:read(target/'features'/f"{c['n']:03}.json") for c in manifest}
    refs = defaultdict(dict)
    for c in cells:
        key = f"{c['at']}_{c['side']}"
        record = inputs[c['n']]['entries'][key]
        assert record['sha'] == c['input_sha']
        refs[c['n'],key][c['dim']] = c['reference']
    horizons, entries, autos = [],[],[]
    roles = {read(path).get('role') for path in (target/'裸图回包').glob('*.json')} - {None,'UNCLEAR'}
    visual_discriminates = len(roles) > 1
    for c in manifest:
        n=c['n']; item=inputs[n]
        assert item['input_sha']==c['sha']
        end, located = (item['entries'][item[k]]['x'] for k in ('last','located'))
        x={**{'end_'+k:v for k,v in end.items()},**{'event_'+k:v for k,v in located.items()},**item['auto']}
        vision_path=target/'裸图回包'/(c['sha']+'.json')
        if use_vision and visual_discriminates and vision_path.exists():
            answer=read(vision_path)
            assert answer['input_sha']==c['sha']
            x['image_position']=answer.get('role','UNCLEAR')
        horizons.append(dict(n=n,x=x,labels={'horizon':c['group']}))
        autos.append(dict(n=n,x=located,key=item['located']))
        for (number,key),labels in refs.items():
            if number==n:
                entries.append(dict(n=n,key=key,x=item['entries'][key]['x'],labels=labels))
    dev=[c for c in manifest if c['split']=='development']
    folds=[([dev[i] for i in a],[dev[i] for i in b])
           for a,b in GroupKFold(4).split(dev,groups=[c['cluster'] for c in dev])]
    folds.append((dev,[c for c in manifest if c['split']=='validation']))
    predictions=[]
    for train,test in folds:
        assert not {c['cluster'] for c in train}&{c['cluster'] for c in test}
        tr,te=({c['n'] for c in group} for group in (train,test))
        htrain,htest=([r for r in horizons if r['n'] in group] for group in (tr,te))
        predicted=fit_outputs(htrain,htest,['horizon'],'labels')
        hpred={r['n']:y['horizon'] for r,y in zip(htest,predicted)}
        etrain=[r for r in entries if r['n'] in tr]
        etest=[r for r in entries if r['n'] in te]
        automatic=[r for r in autos if r['n'] in te]
        combined=etest+automatic
        dimpred=fit_outputs(etrain,combined,DIMS,'labels')
        given=defaultdict(dict)
        for r,raw in zip(etest,dimpred[:len(etest)]):
            given[r['n']][r['key']]=gated(raw)
        for r,raw in zip(automatic,dimpred[len(etest):]):
            n=r['n'];at,side=r['key'].split('_')
            if side=='auto': side=r['x']['v3_direction']
            predictions.append(dict(n=n,horizon=hpred[n],given=given[n],
                                    auto_key=at+'_'+side,auto_grades=gated(raw)))
    by_id={r['n']:r for r in predictions}
    assert len(by_id)==len(predictions)==len(manifest)
    report={}
    for split in ('all','development','validation'):
        cases=[c for c in manifest if c['split']==split or split=='all']
        selected={c['n'] for c in cases}
        rated=[c for c in cells if c['n'] in selected]
        groups=Counter(c['group'] for c in cases)
        hits=Counter(c['group'] for c in cases if c['group']==by_id[c['n']]['horizon'])
        def match(c,auto):
            p=by_id[c['n']]; key=f"{c['at']}_{c['side']}"
            if auto and key!=p['auto_key']:return False
            grades=p['auto_grades'] if auto else p['given'][key]
            return grades[c['dim']]==c['reference']
        report[split]=dict(n=len(cases),correct=sum(hits.values()),by_group={k:[hits[k],v] for k,v in groups.items()},
            six_n=len(rated),given=sum(match(c,False) for c in rated),automatic=sum(match(c,True) for c in rated),
            by_dimension={d:[sum(match(c,False) for c in rated if c['dim']==d),sum(c['dim']==d for c in rated)] for d in DIMS})
    suffix='vision' if use_vision else 'code'
    save(target/(suffix+'-outputs.json'),predictions)
    save(target/(suffix+'-scores.json'),report)
    print(suffix,report['all'],flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path);p.add_argument('study',type=Path);p.add_argument('engine',type=Path)
    arg=p.parse_args();dest=arg.study/'V5'
    prepare(arg.source,arg.study,dest,arg.engine)
    for visual in (False,True): evaluate(arg.study,dest,visual)
