"""Frozen first-initiation clock x PT feature experiment; no new fitting."""
import argparse
from pathlib import Path
import hashlib
from collections import Counter,defaultdict
import joblib
from .audit import read,save
from .contracts import digest,score_case
from .facts import plain
from .research_runtime_v4 import load
from .onset_role_runtime import choose,predict


def run(study,source,out):
    dest=out/'首次启动时点角色2x2';spec=read(dest/'spec.json')
    for path,sha in spec['frozen_sha256'].items():assert hashlib.sha256(Path(path).read_bytes()).hexdigest()==sha
    meta=read(study/'manifest.json');market=read(source/'读图行情.json');profiles=read(study/'learned-events.json')
    ctl=read(out/'active_research_control.json');assert ctl['scores']==[50,315,128]
    names=sorted({v['profile'] for v in profiles.values()});bundles={n:load(study,n) for n in names}
    root=study/'V5/连续性核验/整理中断与承接/原始行情分档回放'
    retrieval={n:joblib.load(root/f'retrieval_detail_{n}.joblib') for n in names}
    time={n:joblib.load(out/f'PT主对照增加时间特征/{n}.joblib') for n in names}
    for name in names:assert set(time[name]['train_sources'])==set(bundles[name].pt['train_sources'])
    controls={'old_pt':read(Path(ctl['predictions'])),'time_pt':read(out/'PT主对照增加时间特征/current/automatic_predictions.json')}
    # Clock receipts are sealed before reading any labels for this experiment.
    choices={}
    for arm in ('old_pt','time_pt'):
        path=dest/arm/'market_clocks.json';path.parent.mkdir(exist_ok=True)
        choices[arm]=read(path) if path.exists() else {}
        for m in meta:
            key=str(m['n'])
            if key in choices[arm]:continue
            name=profiles[key]['profile'];b=bundles[name]
            assert m['cluster'] not in b.pt['train_sources'] and m['cluster'] not in b.original[0]['train_clusters']
            _,_,_,trace=choose(dict(dataset=market[key],sha256=m['sha']),b,retrieval[name],time[name]['model'] if arm=='time_pt' else None)
            assert trace['old']==[controls[arm][key]['bar'],controls[arm][key]['direction']]
            choices[arm][key]=plain(trace);save(path,choices[arm])
        print(arm,'clock counts',Counter(t['status'] for t in choices[arm].values()),flush=True)
    save(dest/'clock_receipt_digest.json',{a:digest(c) for a,c in choices.items()})
    for arm in ('old_pt','time_pt'):
        path=dest/arm/'partial_automatic_predictions.json';pred=read(path) if path.exists() else {};sentinel=any(v.get('unchanged_sentinel') for v in pred.values())
        for m in meta:
            key=str(m['n'])
            if key in pred:continue
            c=choices[arm][key];old=controls[arm][key];changed=c['chosen']!=c['old']
            if not changed and sentinel:pred[key]={**old,'replayed':False,'reused_from':f'old_clock_{arm}'}
            else:
                name=profiles[key]['profile'];r=predict(dict(dataset=market[key],sha256=m['sha']),bundles[name],retrieval[name],time[name]['model'] if arm=='time_pt' else None)
                assert r['clock_role']==c
                pred[key]=dict(bar=r['bar'],direction=r['direction'],grades=r['grades'],group=r['research_horizon'],replayed=True,clock_role=c)
                if not changed:
                    assert (r['bar'],r['direction'],r['grades'],r['research_horizon'])==(old['bar'],old['direction'],old['grades'],old['group'])
                    pred[key]['unchanged_sentinel']=True;sentinel=True
                print(arm,m['n'],'full inference',c['old'],'->',c['chosen'],flush=True)
            save(path,pred)
        save(dest/arm/'automatic_predictions.json',pred)
    cells=read(study/'full-visits-cells.json');scores={}
    for clock in ('old_clock','role_clock'):
        for arm in ('old_pt','time_pt'):
            pred=controls[arm] if clock=='old_clock' else read(dest/arm/'automatic_predictions.json')
            stats=defaultdict(Counter);changes=[];dims=defaultdict(Counter);groups=defaultdict(Counter)
            for m in meta:
                key=str(m['n']);cs=[c for c in cells if c['n']==m['n']];old=controls['old_pt'][key];a=pred[key];x=score_case(old,cs);y=score_case(a,cs)
                for scope in ('all',m['split']):stats[scope].update(cases=1,cells=len(cs),old_exact=x['exact'],new_exact=y['exact'],old_flat=x['correct'],new_flat=y['correct'],old_group=old['group']==m['group'],new_group=a['group']==m['group'],gain=y['exact'] and not x['exact'],loss=x['exact'] and not y['exact'],reused=clock=='old_clock' or not a['replayed'])
                for c in cs:dims[c['dim']].update(total=1,correct=(a['bar'],a['direction'],a['grades'][c['dim']])==(c['at'],c['side'],c['reference']))
                groups[m['group']].update(total=1,correct=a['group']==m['group'])
                if (old['bar'],old['direction'],old['grades'],old['group'])!=(a['bar'],a['direction'],a['grades'],a['group']):changes.append(dict(n=m['n'],split=m['split'],cluster=m['cluster'],old=old,new=a,old_exact=x['exact'],new_exact=y['exact']))
            name=f'{clock}_{arm}';scores[name]=dict(stats=stats,dimensions=dims,groups=groups,changes=changes,unscored_items=182*6-len(cells),unscored_policy='Not assigned or added to the601 denominator')
            save(dest/f'{name}_score.json',scores[name]);print(name,dict(stats),flush=True)
    save(dest/'factorial_score.json',scores)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for arg in ('study','source','out'):p.add_argument(arg,type=Path)
    run(**vars(p.parse_args()))
