"""Single-factor removal of DN columns from the frozen TY grade head."""
import argparse
from collections import Counter,defaultdict
from pathlib import Path
import sys
import joblib
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from .audit import read,save
from .contracts import Context,digest
from .ty import KEEP,NAMES,PriorOnlyTYHead

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from v5_terminal_span import measure


def run(study,source,out):
    dest=out/'TY仅前置事实';trial=study/'V5/连续性核验'
    if not (dest/'spec.json').exists():raise ValueError('Freeze spec first')
    cells=[c for c in read(study/'full-visits-cells.json') if c['dim']=='ty']
    meta={r['n']:r for r in read(study/'manifest.json')};data=read(source/'读图行情.json')
    profiles=read(study/'learned-events.json');observed={}
    saved={(r['n'],r['at'],r['side']):r for r in read(out/'raw_head_baseline.json')['records']}
    for c in cells:
        n=c['n'];context=Context.freeze(data[str(n)],c['at'],c['side'])
        assert digest(context.dataset)==c['input_sha']
        observed[n]=measure(context.dataset['bars'],context.side)
    predictions={};fits={}
    for name in sorted({r['profile'] for r in profiles.values()}):
        base=joblib.load(trial/f'前置修正组合回放/{name}.joblib')
        allowed=set(base['train_clusters']);train=[c for c in cells if meta[c['n']]['cluster'] in allowed]
        assert all(meta[c['n']]['split']=='development' for c in train)
        X=[np.asarray(observed[c['n']]['facts'])[list(KEEP)] for c in train]
        y=[c['reference'] for c in train]
        model=make_pipeline(StandardScaler(),LogisticRegression(C=.08,max_iter=500)).fit(X,y)
        joblib.dump(dict(model=model,train_clusters=sorted(allowed),columns=list(KEEP),
            spec_sha=digest(read(dest/'spec.json'))),dest/f'{name}.joblib')
        fits[name]=dict(cases=len(train),classes=Counter(y),clusters=len({meta[c['n']]['cluster'] for c in train}))
        head=PriorOnlyTYHead(model)
        for c in cells:
            n=c['n']
            if profiles[str(n)]['profile']!=name:continue
            assert meta[n]['cluster'] not in allowed
            v=observed[n]['facts'];old=str(base['ty'].predict([v])[0]);new=str(head.predict([v])[0])
            facts=dict(zip(NAMES,np.asarray(v)[list(KEEP)].tolist()))
            assert new==head.grade_facts(facts)
            assert old==saved[n,c['at'],c['side']]['grades']['ty']
            predictions[n]=dict(at=c['at'],side=c['side'],profile=name,input_sha=c['input_sha'],
                old=old,new=new,span=observed[n]['span'],launch=observed[n]['launch'],facts=facts)
    save(dest/'raw_predictions.json',predictions)
    stats=defaultdict(Counter);rows=[]
    for c in cells:
        n=c['n'];r=predictions[n];x=r['old']==c['reference'];y=r['new']==c['reference']
        for scope in ('all',meta[n]['split'],c['reference']):
            stats[scope].update(total=1,old_correct=x,new_correct=y,gain=y and not x,loss=x and not y)
        if r['old']!=r['new']:rows.append(dict(n=n,symbol=meta[n]['symbol'],split=meta[n]['split'],
            old=r['old'],new=r['new'],reference=c['reference'],span=r['span']))
    assert stats['all']['old_correct']==34
    save(dest/'score.json',dict(stats=stats,changes=rows,fits=fits,
        caveat='Raw TY grading at reference context only; no autonomous improvement claim.'))
    print(dict(stats))


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('study','source','out'):p.add_argument(arg,type=Path)
    run(**vars(p.parse_args()))
