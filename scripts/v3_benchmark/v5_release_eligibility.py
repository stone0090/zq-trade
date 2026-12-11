"""Can observable prices discriminate a graded release from a stopped branch?"""
import argparse
from collections import Counter
from pathlib import Path

from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from evaluate_v3_frozen import read,save,fingerprint
from v3_entry_events import measure_entry,measure_repeated_tests


def facts(bars,side):
    e=measure_entry(bars,side);v=measure_repeated_tests(bars,side)
    return [e[k] for k in ('price_band_width','gap_at_start','body_advance','band_cross_margin',
            'rejection_at_end','tail_8_width','tail_16_drift','tail_8_to_edge','prior_push_64',
            'since_peak_64','giveback_64')]+[v[k] for k in sorted(v) if k.startswith('visits_120')]


def run(study,source,out):
    data=read(source/'读图行情.json');manifest=read(study/'manifest.json');cells=read(study/'full-visits-cells.json')
    coord={(c['n'],c['dim']):c for c in cells}
    docs={r['n']:read(source/f"{r['n']:03}_逐维精读.json") for r in manifest}
    events=read(study/'learned-events.json')
    rows=[];skipped=[]
    for r in manifest:
        n=r['n'];ref=docs[n];assert fingerprint(ref)==r['annotation_sha']
        if not(ref['dl_grade']=='S' and 'B' in (ref['pt_grade'],ref['lk_grade'])
               and all(ref[k] in ('A','S','B') for k in ('pt_grade','lk_grade'))):continue
        entry=coord[n,'dl']
        included=[coord[n,d]['input_sha'] for d in ('pt','lk','sf') if (n,d) in coord]
        if any(h!=entry['input_sha'] for h in included):
            skipped.append(n);continue
        bars=data[str(n)]['bars'][:entry['at']+1]
        assert fingerprint({**data[str(n)],'bars':bars,'cutoff':bars[-1]['time']})==entry['input_sha']
        rows.append(dict(n=n,cluster=r['cluster'],split=r['split'],x=facts(bars,entry['side']),
                         evaluated=ref['sf_grade'] in ('1st','2nd','3rd')))
    history=[];counter=Counter()
    for path in (study/'profiles-visits').glob('*.json'):
        train_clusters=set(read(path)['train_clusters'])
        tr=[r for r in rows if r['cluster'] in train_clusters and r['split']=='development']
        mdl=make_pipeline(StandardScaler(),LogisticRegression(C=.12,class_weight='balanced',max_iter=500))
        mdl.fit([r['x'] for r in tr],[r['evaluated'] for r in tr])
        for r in rows:
            if events[str(r['n'])]['profile']!=path.stem:continue
            assert r['cluster'] not in train_clusters
            pred=bool(mdl.predict([r['x']])[0]);actual=r['evaluated']
            counter[f'{int(actual)} → {int(pred)}']+=1
            history.append(dict(n=r['n'],profile=path.stem,actual=actual,predicted=pred))
    assert len(history)==len(rows)
    save(out/'report.json',dict(cases=len(rows),skipped=skipped,confusion=counter,results=history))
    print(len(rows),skipped,counter)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('study','source','out'):p.add_argument(arg,type=Path)
    a=p.parse_args();run(a.study,a.source,a.out)
