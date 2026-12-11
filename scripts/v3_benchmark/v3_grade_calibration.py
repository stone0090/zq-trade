"""Isolated shallow supervised challenger; requires scikit-learn only for this evaluation."""
import argparse
from collections import Counter
import json
from pathlib import Path

from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import GroupKFold

from v3_entry_events import DIMS, RATED, ORDER, STAGES, gated


def vector(row):
    return [row['features'][k] for k in sorted(row['features'])] + [
        (STAGES if d=='sf' else ORDER).get(row['grades'][d+'_grade'],-1) for d in DIMS]


def evaluate(train, test, events=False, export=None):
    modes = {}
    models = {}
    for dim in DIMS:
        usable=[r for r in train if r['reference'][dim] in RATED]
        modes[dim]=Counter(r['reference'][dim] for r in usable).most_common(1)[0][0]
        if dim in ('dl','pt','lk') or events:
            forest=RandomForestClassifier(n_estimators=120,max_depth=3,min_samples_leaf=5,
                                          class_weight=('balanced_subsample' if not events or dim=='dl' else None),
                                          random_state=711,n_jobs=1)
            models[dim]=forest.fit([vector(r) for r in usable],[r['reference'][dim] for r in usable])
    if export:
        data = dict(version='v3-entry-events-1', features=sorted(train[0]['features']),
                    train_clusters=sorted({r['cluster'] for r in train}), dimensions={})
        for dim, model in models.items():
            trees = []
            for estimator in model.estimators_:
                tree = estimator.tree_
                leaves = tree.value[:,0,:]
                leaves = leaves / leaves.sum(axis=1, keepdims=True)
                trees.append(dict(left=tree.children_left.tolist(), right=tree.children_right.tolist(),
                                  feature=tree.feature.tolist(), threshold=tree.threshold.tolist(),
                                  probabilities=leaves.tolist()))
            data['dimensions'][dim] = dict(classes=model.classes_.tolist(), trees=trees)
        export.parent.mkdir(parents=True, exist_ok=True)
        export.write_text(json.dumps(data,ensure_ascii=False,separators=(',',':')))
    guesses={dim:mdl.predict([vector(r) for r in test]) for dim,mdl in models.items()}
    results=[]
    for i,r in enumerate(test):
        raw={d:r['grades'][d+'_grade'] for d in DIMS}
        pred={**raw,**{dim:str(values[i]) for dim,values in guesses.items()}}
        f=r['features']
        if max([f['v3_count'],*[f[f'w{k}_count'] for k in (32,64,96)]]) < 90:
            pred['dl']='C'
        if events and pred['dn'] in ('S','A') and r['features']['body_advance']<=0:
            pred['dn']='待定'
        results.append(dict(n=r['n'],split=r['split'],reference=r['reference'],current_v3=raw,
                            gated_v3=gated(raw),candidate=gated(pred),dev_mode=gated(modes)))
    return results


def score(rows, arm):
    by_dim={}
    exact=0
    for d in DIMS:
        rated=[r for r in rows if r['reference'][d] in RATED]
        by_dim[d]=[sum(r[arm][d]==r['reference'][d] for r in rated),len(rated)]
    for r in rows:
        rated=[d for d in DIMS if r['reference'][d] in RATED]
        exact+=bool(rated) and all(r[arm][d]==r['reference'][d] for d in rated)
    blocked=[(r,d) for r in rows for d in DIMS if r['reference'][d]=='不适用']
    return dict(by_dim=by_dim,correct=sum(h for h,n in by_dim.values()),
                total=sum(n for h,n in by_dim.values()),cases=len(rows),all_rated_correct=exact,
                inapplicable_with_grade=sum(r[arm][d] in RATED for r,d in blocked),
                inapplicable=len(blocked))


def run(out, source=None, visits=False):
    rows=[json.loads(p.read_text()) for p in sorted((out/'entries').glob('*.json'))]
    if source:
        from v3_entry_events import measure_entry, measure_repeated_tests
        datasets=json.loads((source/'读图行情.json').read_text())
        for row in rows:
            bars=datasets[str(row['n'])]['bars'][:row['endpoint']+1]
            row['features'].update(measure_entry(bars,row['side']))
            if visits:
                row['features'].update(measure_repeated_tests(bars,row['side']))
    dev=[r for r in rows if r['split']=='development']
    validation=[r for r in rows if r['split']=='validation']
    profiles=out/('profiles-visits' if visits else 'profiles')
    folds=GroupKFold(4).split(dev,groups=[r['cluster'] for r in dev])
    results=[]
    for fold,(train,test) in enumerate(folds):
        results.extend(evaluate([dev[k] for k in train],[dev[k] for k in test],bool(source),
                                profiles/f'fold-{fold}.json' if source else None))
    results.extend(evaluate(dev,validation,bool(source),
                            profiles/'development.json' if source else None))
    report={}
    for split in ('all','development','validation'):
        group=[r for r in results if split=='all' or r['split']==split]
        report[split]={arm:score(group,arm) for arm in ('current_v3','gated_v3','candidate','dev_mode')}
    for name,data in [('entry-predictions',results),('entry-scores',report)]:
        (out/(name+('-visits' if visits else '-events' if source else '')+'.json')).write_text(json.dumps(data,ensure_ascii=False,indent=2))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output',type=Path)
    parser.add_argument('--source',type=Path,help='Enable event-local measurements')
    parser.add_argument('--visits',action='store_true')
    args=parser.parse_args()
    run(args.output,args.source,args.visits)
