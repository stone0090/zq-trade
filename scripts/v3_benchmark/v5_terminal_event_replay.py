"""Test whether locating a shelf and its intervening damage improves the joint frozen decision."""
import argparse
from collections import Counter,defaultdict
from pathlib import Path

import joblib
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from evaluate_v3_frozen import read,save,fingerprint
from v3_entry_events import gated
from v5_break_and_reclaim import shelf
from v5_joint_replay import case_features
from v5_onset_rank import arrays
from v5_terminal_localizer import load_charts, model, window_rows
from v5_terminal_span import measure


def measurements(entry, rank):
    opts=entry['opts']
    i=int(np.argmax(rank.decision_function(entry['matrix']))) if rank else int(np.argmax([r[2] for r in opts]))
    start,end,_,facts=opts[i]
    launch=entry['old']['launch']
    # An out-of-order proposal cannot evidence a consolidated phase before launch.
    ordered=end<launch
    last=max(end+1,launch)
    event=shelf(entry['prices'],start,end,last)
    evidence=[end-start+1,launch-end-1,int(ordered),event['zone'][1]-event['zone'][0],
              event['damage'] is not None,event['touch'] is not None,event['settle'] is not None,
              launch-event['damage'] if event['damage'] is not None else 0]
    evidence[3]/=event['unit']
    return [*entry['old']['facts'],*facts,*evidence],dict(span=[start,end],launch=launch,ordered=ordered,
                damage=event['damage'],touch=event['touch'],settle=event['settle'])


def run(study,source,trial):
    hard_ids={r['n'] for r in read(trial/'完整性与分层.json')['cases'] if r['hard']}
    manifest=read(study/'manifest.json');ds=read(source/'读图行情.json')
    cells=read(study/'full-visits-cells.json');targets={c['n']:c for c in cells if c['dim']=='ty'}
    annotated=load_charts(study,source,trial)
    corrections={r['n']:r['changed'] for r in read(trial/'DL九十根临界位置回放.json')['rows'] if r['arm']=='conservative'}
    auto=read(trial/'DL九十根单路回放/predictions.json')
    models={p.stem:joblib.load(p) for p in (trial/'前置修正组合回放').glob('*.joblib')}
    entries={};joints={}
    for m in manifest:
        n=m['n'];data=ds[str(n)];j=read(trial/f'前置修正组合回放/predictions/{n:03}.json')
        assert fingerprint(data)==m['sha']==j['source']
        joints[n]=j;ak=f"{j['at']}_{j['side']}";b=models[j['profile']]
        cs=targets.get(n)
        for key,g in {**j['given'],ak:j['grades']}.items():
            needed=(cs and key==f"{cs['at']}_{cs['side']}") or g['sf'] in ('1st','2nd')
            if not needed:continue
            ix,side=key.split('_');at=int(ix)
            rows=data['bars'][:at+1]
            opts=window_rows(rows,side);old=measure(rows,side)
            context=case_features(data,at,side,b['features'])
            if cs and key==f"{cs['at']}_{cs['side']}":assert context['sha']==cs['input_sha']
            vector=np.asarray(context['vector'],dtype=np.float32)
            dn=str(b['grades']['dn'].predict([vector])[0])
            if dn in ('A','S') and vector[b['features'].index('body_advance')]<=0:dn='待定'
            entries[n,key]=dict(opts=opts,matrix=np.asarray([v[3] for v in opts]),prices=arrays(rows,side),
                                old=old,dn=dn,sha=context['sha'])
    scores=defaultdict(Counter);rows=[]
    for profile,b in models.items():
        groups=set(b['train_clusters'])
        train=[m for m in manifest if m['cluster'] in groups and m['split']=='development' and m['n'] in targets]
        eligible=[r for r in annotated if r['cluster'] in groups and r['split']=='development']
        outer=model(eligible)
        inner={g:model([r for r in eligible if r['cluster']!=g]) for g in {m['cluster'] for m in train}}
        x=defaultdict(list);y=[]
        for m in train:
            n=m['n'];c=targets[n];entry=entries[n,f"{c['at']}_{c['side']}"]
            y.append(c['reference'])
            x['control'].append(entry['old']['facts'])
            for name,rank in [('formula',None),('learned',inner[m['cluster']])]:
                v,_=measurements(entry,rank)
                x[name].append(v)
        heads={k:make_pipeline(StandardScaler(),LogisticRegression(C=.08,max_iter=500)).fit(v,y) for k,v in x.items()}
        for m in manifest:
            n=m['n'];j=joints[n]
            if j['profile']!=profile:continue
            assert m['cluster'] not in groups
            ak=f"{j['at']}_{j['side']}";origin={**j['given'],ak:j['grades']}
            hard=m['n'] in hard_ids
            for arm,rank in [('control',None),('formula',None),('learned',outer)]:
                grades={};details={}
                for key,g in origin.items():
                    base=gated({**g,'dl':'C'}) if key in corrections[n] else g
                    grades[key]=base
                    if base['sf'] not in ('1st','2nd'):continue
                    entry=entries[n,key]
                    if arm=='control':vec=entry['old']['facts']
                    else:vec,details[key]=measurements(entry,rank)
                    ty=str(heads[arm].predict([vec])[0]);new=gated({**base,'ty':ty,'dn':entry['dn']})
                    if arm=='control':assert new==base
                    grades[key]=new
                for c in (c for c in cells if c['n']==n):
                    key=f"{c['at']}_{c['side']}";dim=c['dim'];hit=grades[key][dim]==c['reference']
                    for scope in ['all',m['split'],dim]+(['hard'] if hard else []):
                        scores[arm+'/'+scope].update(cells=1,given=int(hit),strict=int(hit and key==ak))
                rows.append(dict(n=n,profile=profile,arm=arm,grades=grades,locations=details,horizon=auto[str(n)]['horizon']))
    assert (scores['control/all']['given'],scores['control/all']['strict'])==(414,304)
    save(trial/'整理中断与承接/全库级联回放.json',dict(scores=scores,rows=rows))
    for a in ('control','formula','learned'): print(a,scores[a+'/all'],scores[a+'/ty'],scores[a+'/dn'],scores[a+'/validation'])


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ('study','source','trial'):p.add_argument(k,type=Path)
    a=p.parse_args()
    run(**vars(a))
