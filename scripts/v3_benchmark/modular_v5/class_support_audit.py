"""Independent per-dimension fallback experiment for unseen fitted classes."""
import argparse
from collections import Counter,defaultdict
from pathlib import Path
import joblib
from .audit import read,save
from .contracts import digest


def fallback(original,legacy,classes,vocabulary):
    return legacy if legacy in vocabulary and legacy not in classes else original


def run(study,source,out):
    dest=out/'未覆盖等级回退';spec=read(dest/'spec.json');vocab=spec['vocabulary']
    meta={m['n']:m for m in read(study/'manifest.json')}
    original=read(out/'raw_head_baseline.json')['records']
    features={n:read(study/f'V5/features/{n:03}.json') for n in meta}
    models={p.stem:joblib.load(p) for p in (study/'V5/连续性核验/前置修正组合回放').glob('*.joblib')}
    predictions=[];support={}
    for name,b in models.items():
        support[name]={d:list(map(str,(b['ty'] if d=='ty' else b['grades'][d]).classes_)) for d in vocab}
    for row in original:
        n=row['n'];name=row['profile'];bundle=models[name]
        assert row['cluster'] not in bundle['train_clusters']
        f=features[n];assert f['input_sha']==meta[n]['sha']
        entry=f['entries'][f"{row['at']}_{row['side']}"];assert entry['sha']==row['input_sha']
        legacy={d:entry['x']['v3_'+d+'_grade'] for d in vocab}
        new={d:fallback(row['grades'][d],legacy[d],support[name][d],vocab[d]) for d in vocab}
        predictions.append(dict(n=n,at=row['at'],side=row['side'],input_sha=row['input_sha'],profile=name,
                                old=row['grades'],legacy=legacy,new=new))
    save(dest/'predictions.json',predictions)
    lookup={(r['n'],r['at'],r['side']):r for r in predictions};stats=defaultdict(Counter);rows=[]
    for c in read(study/'full-visits-cells.json'):
        n=c['n'];d=c['dim'];r=lookup[n,c['at'],c['side']];assert r['input_sha']==c['input_sha']
        a=r['old'][d];b=r['new'][d];ref=c['reference'];x=a==ref;y=b==ref
        for scope in ('all',meta[n]['split']):
            stats[d+'/'+scope].update(total=1,old_correct=int(x),new_correct=int(y),
                gain=int(y and not x),loss=int(x and not y),changed=int(a!=b),
                reference_class_unseen=int(ref not in support[r['profile']][d]))
        if a!=b:rows.append(dict(n=n,dim=d,split=meta[n]['split'],old=a,new=b,reference=ref,
                                profile=r['profile'],training_classes=support[r['profile']][d]))
    save(dest/'score.json',dict(stats=stats,changes=rows,class_support=support,
        caveat='Each dimension is an independent raw-grade arm. No combined or automatic score is claimed.'))
    print(dict(stats));print('changes',rows)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('study','source','out'):p.add_argument(arg,type=Path)
    run(**vars(p.parse_args()))
