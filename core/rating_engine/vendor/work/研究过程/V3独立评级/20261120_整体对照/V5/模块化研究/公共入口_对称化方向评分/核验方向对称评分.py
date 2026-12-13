from pathlib import Path
import json
from collections import Counter
import numpy as np
import joblib
from scripts.v3_benchmark.modular_v5.contracts import digest

dest=Path(__file__).resolve().parent
root=dest.parent
study=root.parents[1]
def read(path):
    return json.loads(Path(path).read_text())

def save(name,data):
    target=dest/name
    if target.exists():
        assert read(target)==json.loads(json.dumps(data))
    else:
        target.write_text(json.dumps(data,indent=2,ensure_ascii=False))

def symmetric(model, features):
    X=np.asarray(features)
    one=np.ones(len(X))
    pos=model.predict_proba(np.column_stack((X,one)))[:,1]
    neg=model.predict_proba(np.column_stack((X,-one)))[:,1]
    return (pos+neg)/2,pos,neg

def run():
    prior=root/'入口显式候选方向'
    profiles=read(study/'learned-events.json')
    meta={str(m['n']):m for m in read(study/'manifest.json')}
    old=read(prior/'market_clocks.json')
    archive=read(root/'当前定位覆盖与排序复核/sealed_market_choices.json')
    spec=read(prior/'spec.json')
    fits=read(prior/'fit_verification.json')
    models={name:joblib.load(prior/f'{name}.joblib') for name in fits}
    selected={}
    for k,m in meta.items():
        name=profiles[k]['profile']
        saved=models[name]
        assert saved['spec_sha']==digest(spec) and saved['train_clusters']==fits[name]['train_clusters']
        assert m['cluster'] not in saved['train_clusters']
        model=saved['model']
        facts=read(root/f"入口启动前原父窗长度/market_facts/{int(k):03}.json")
        r=archive[k]; coords=facts['coords']
        assert facts['market_sha']==r['market_sha']==m['sha'] and coords==r['coords']
        avg,pos,neg=symmetric(model,facts['original16'])
        old_prob=np.where([c[1]=='long' for c in coords],pos,neg)
        i=int(old_prob.argmax())
        assert coords[i][:2]==[old[k]['bar'],old[k]['direction']] and old_prob[i]==old[k]['score']
        j=max(r['order'],key=avg.__getitem__)
        selected[k]=dict(clock=coords[j][:2],old=r['selected'],score=float(avg[j]),ties=int(sum(avg==avg[j])),profile=name,market_sha=m['sha'])
    save('冻结选点.json',selected)
    fixtures=read(prior/'geometry_mirror_stress.json')['rows']
    mirror=[]
    for f in fixtures:
        n=f['n'];k=str(n);r=read(root/f'入口几何反应价距离_单位化并列/mirror_matrix_{n:03}.json')
        prob,*_=symmetric(models[profiles[k]['profile']]['model'],r['original16'])
        indices=np.flatnonzero(prob==prob.max())
        flipped=lambda c:[c[0],'long' if c[1]=='short' else 'short']
        # When multiple rows tie, the stress test cannot certify the mirrored
        # tie-break without the complete ranking receipt for that mirrored input.
        clocks=[r['coords'][i][:2] for i in indices]
        expected=flipped(selected[k]['clock'])
        mirror.append(dict(n=n,expected=expected,best=clocks,unique_hit=clocks==[expected]))
    cells=read(study/'full-visits-cells.json')
    ctl=read(root/'active_research_control.json')
    receipts=read(ctl['context_receipts'])['records']
    rows=[]
    for k,r in selected.items():
        n=int(k)
        tests=[c for c in cells if c['n']==n]
        row=dict(n=n,split=meta[k]['split'],short=any(c['side']=='short' for c in tests))
        for label in ['old','clock']:
            c=r[label];matches=[v for v in tests if c==[v['at'],v['side']]]
            hits=0
            for v in matches:
                obs=receipts[f"{k}/{c[0]}_{c[1]}"]
                assert v['input_sha']==obs['input_sha']
                hits+=obs['grades'][v['dim']]==v['reference']
            row[label]=dict(point=c,flat=hits,exact=hits==len(tests),aligned=len(matches)==len(tests))
        rows.append(row)
    stats={}
    for split in ['development','validation','all']:
        rr=[r for r in rows if r['split']==split or split=='all']
        new=[r['clock'] for r in rr]
        stats[split]=dict(exact=sum(a['exact'] for a in new),flat=sum(a['flat'] for a in new),positions=sum(a['aligned'] for a in new),
                          gains=[r['n'] for r in rr if r['clock']['exact'] and not r['old']['exact']],
                          losses=[r['n'] for r in rr if not r['clock']['exact'] and r['old']['exact']],
                          side=dict(Counter(a['point'][1] for a in new)))
    assert sum(r['old']['exact'] for r in rows)==62 and sum(r['old']['flat'] for r in rows)==330
    shorts=[r for r in rows if r['short']]
    save('模块评分.json',dict(stats=stats,rows=rows,shorts=shorts,mirror=mirror))
    print(stats); print('shorts',[(r['n'],r['old'],r['clock']) for r in shorts]);print('mirror',sum(r['unique_hit'] for r in mirror),len(mirror))
if __name__=='__main__':run()

