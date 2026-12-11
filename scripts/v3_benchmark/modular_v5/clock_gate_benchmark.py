"""Source-nested arbitration, with immutable frozen candidate producers."""
import argparse
from pathlib import Path
from collections import Counter,defaultdict
import hashlib
import joblib
import numpy as np
from sklearn.base import clone
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from .audit import read,save
from .contracts import digest
from .research_runtime_v4 import load
from .clock_gate import event_views,design,choose


def run(study,source,out):
    dest=out/'入口双视角来源隔离选择';spec=read(dest/'spec.json');trial=study/'V5/连续性核验'
    meta=read(study/'manifest.json');by={m['n']:m for m in meta};profiles=read(study/'learned-events.json')
    data=read(source/'读图行情.json');cells=read(study/'full-visits-cells.json');dl={c['n']:c for c in cells if c['dim']=='dl'}
    # Preserve the exact original producer fit order, not annotation visitation.
    refs={r['n']:r for r in (read(p) for p in (study/'entries').glob('*.json'))}
    names=sorted({r['profile'] for r in profiles.values()});bundles={n:load(study,n) for n in names}
    fixed={n:(bundles[n].original[0]['locator'],joblib.load(trial/f'整理中断与承接/原始行情分档回放/retrieval_detail_{n}.joblib')) for n in names}
    groups={n:set(bundles[n].original[0]['train_clusters']) for n in names};known={tuple(sorted(g)):fixed[n] for n,g in groups.items()}
    views={}
    for m in meta:
        n=m['n'];assert digest(data[str(n)])==m['sha'];views[n]=event_views(data[str(n)])
    producer_checks={}
    def producers(allowed):
        identity=tuple(sorted(allowed))
        if identity in known:return known[identity]
        token=digest(list(identity))[:20];path=dest/f'inner-{token}.joblib'
        if path.exists():
            saved=joblib.load(path);assert saved['train_clusters']==list(identity) and saved['spec_sha']==digest(spec);known[identity]=saved['heads'];return saved['heads']
        xx={k:[] for k in ('old','retrieval')};yy=[];ww=[];trained=[]
        for n,r in refs.items():
            if r['cluster'] not in allowed:continue
            assert by[n]['split']=='development'
            coords,v=views[n];target=np.asarray([c[:2]==(r['endpoint'],r['side']) for c in coords])
            if not target.any():continue
            for k in xx:xx[k].extend(v[k])
            yy.extend(target);ww.extend(np.where(target,1.,1/max(1,sum(~target))));trained.append(n)
        template=fixed[names[0]];heads=tuple(clone(template[i]).fit(xx[k],yy,sample_weight=ww) for i,k in enumerate(('old','retrieval')))
        joblib.dump(dict(train_clusters=list(identity),heads=heads,training_cases=trained,spec_sha=digest(spec)),path)
        known[identity]=heads;return heads
    # Reproduce the original development producer, without overwriting it.
    name='development';allowed=groups[name];xx={k:[] for k in ('old','retrieval')};yy=[];ww=[]
    for n,r in refs.items():
        if r['cluster'] not in allowed:continue
        coords,v=views[n];target=np.asarray([c[:2]==(r['endpoint'],r['side']) for c in coords])
        if not target.any():continue
        for k in xx:xx[k].extend(v[k])
        yy.extend(target);ww.extend(np.where(target,1.,1/max(1,sum(~target))))
    for i,k in enumerate(('old','retrieval')):
        rebuilt=clone(fixed[name][i]).fit(xx[k],yy,sample_weight=ww)
        old_prob=fixed[name][i].predict_proba(xx[k]);new_prob=rebuilt.predict_proba(xx[k])
        np.testing.assert_allclose(old_prob,new_prob,rtol=1e-12,atol=1e-12)
        producer_checks[k]=dict(rows=len(yy),max_abs_probability_error=float(np.max(abs(old_prob-new_prob))))
    save(dest/'producer_reproduction.json',producer_checks)
    gates={};training={}
    for name in names:
        allowed=groups[name];rows=[];used=[]
        for blocked in sorted(allowed):
            inner=allowed-{blocked};heads=producers(inner)
            assert not(inner&({m['cluster'] for m in meta if profiles[str(m['n'])]['profile']==name}|{blocked}))
            for m in meta:
                n=m['n']
                if m['split']!='development' or m['cluster']!=blocked:continue
                coords,v=views[n];i,j,x=design(coords,v,*heads)
                ref=(dl[n]['at'],dl[n]['side']);old=coords[i][:2]==ref;new=coords[j][:2]==ref
                if i==j or old==new:continue  # neither-correct is unknown, not a keep-original label
                rows.append((n,blocked,x,bool(new)));used.append(dict(n=n,held_source=blocked,producer_train_clusters=sorted(inner),old=list(coords[i][:2]),retrieval=list(coords[j][:2]),target_retrieval=bool(new)))
        counts=Counter(y for n,g,x,y in rows);source_counts=Counter(g for n,g,x,y in rows)
        if min(counts.get(k,0) for k in (False,True))>=2:
            gate=make_pipeline(StandardScaler(),LogisticRegression(C=.2,class_weight='balanced',max_iter=500))
            gate.fit([x for n,g,x,y in rows],[y for n,g,x,y in rows],logisticregression__sample_weight=[len(rows)/(len(source_counts)*source_counts[g]) for n,g,x,y in rows])
        else:gate=None
        gates[name]=gate;training[name]=dict(examples=len(rows),classes={str(k):int(v) for k,v in counts.items()},sources=len(source_counts),gate_available=gate is not None)
        joblib.dump(dict(model=gate,train_clusters=sorted(allowed),training=used,spec_sha=digest(spec)),dest/f'gate-{name}.joblib')
        print('gate',name,training[name],flush=True)
    save(dest/'training.json',training)
    predictions={t:{} for t in (.5,.75)};traces={t:{} for t in predictions}
    control=read(out/'active_research_control.json');base=read(Path(control['predictions']))
    for m in meta:
        n=m['n'];name=profiles[str(n)]['profile'];coords,v=views[n];assert m['cluster'] not in groups[name]
        for threshold in predictions:
            index,trace=choose(coords,v,*fixed[name],gates[name],threshold)
            assert coords[trace['old']][:2]==(base[str(n)]['bar'],base[str(n)]['direction'])
            predictions[threshold][str(n)]=dict(bar=coords[index][0],direction=coords[index][1],profile=name,source_sha=m['sha'])
            traces[threshold][str(n)]={**trace,'old':list(coords[trace['old']][:2]),'retrieval':list(coords[trace['retrieval']][:2]),'chosen':list(coords[index][:2])}
    for threshold,rows in predictions.items():save(dest/f'clocks-{threshold}.json',rows);save(dest/f'trace-{threshold}.json',traces[threshold])
    # Clocks are already frozen; current GT-bound point receipts enter only this scorer.
    points=read(out/'当前逐维上下文/receipts.json');assert points['recipe']==control['variant']
    stats=defaultdict(Counter);changes=[]
    for threshold,rows in predictions.items():
        for m in meta:
            n=m['n'];b=base[str(n)];a=rows[str(n)];cs=[c for c in cells if c['n']==n];old=[];new=[]
            for c in cs:
                r=points['records'][f"{n}/{c['at']}_{c['side']}"];assert r['input_sha']==c['input_sha']
                old.append((b['bar'],b['direction'],b['grades'][c['dim']])==(c['at'],c['side'],c['reference']))
                new.append((a['bar'],a['direction'])==(c['at'],c['side']) and r['grades'][c['dim']]==c['reference'])
            changed=(a['bar'],a['direction'])!=(b['bar'],b['direction'])
            for scope in ('all',m['split']):stats[str(threshold)+'/'+scope].update(cases=1,cells=len(cs),old_exact=all(old),new_exact=all(new),old_flat=sum(old),new_flat=sum(new),gain=all(new) and not all(old),loss=all(old) and not all(new),changed=changed)
            if changed:changes.append(dict(threshold=threshold,n=n,split=m['split'],old=[b['bar'],b['direction']],new=[a['bar'],a['direction']],old_exact=all(old),new_exact=all(new)))
        assert [stats[str(threshold)+'/all'][k] for k in ('old_exact','old_flat')]==control['scores'][:2]
    save(dest/'cached_score.json',dict(stats=stats,changes=changes,training=training,scope='Actual whole/flat score under locked market choices and independently verified point cache; final groups still require full inference.'))
    print('cached',dict(stats),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('study','source','out'):p.add_argument(arg,type=Path)
    run(**vars(p.parse_args()))
