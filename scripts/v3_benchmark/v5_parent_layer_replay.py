"""Replay the physically measured price-layer comparison on every actual and given entry."""
import argparse
import subprocess
import sys
from collections import Counter,defaultdict
from contextlib import ExitStack
from pathlib import Path

import joblib
import numpy as np

from evaluate_v3_frozen import read,save,fingerprint
from v5_fusion import legacy_prediction
from v5_joint_replay import case_features,score_entry
from v5_legacy_parent_choice import hit


def earlier_visits(rows, core):
    upper=float(np.quantile([r['High'] for r in core],.9))
    floor=float(np.quantile([r['Low'] for r in core],.1))
    unit=max(float(np.median([r['High']-r['Low'] for r in portion])) for portion in (rows,core))
    edge=upper-.4*unit
    depth=max(1.5*unit,.2*(upper-floor))
    active=False
    completed=[]
    for r in rows:
        if active and r['High']<edge and r['Low']<=edge-depth:
            completed.append(r['id'])
            active=False
        elif not active and r['Low']<=upper+.4*unit and r['High']>=edge:
            active=True
    return completed


def choose(bars,at,base,legacy,retest=False):
    if base is None:return None,[]
    candidates=[s for s in legacy if s and all(isinstance(v,int) for v in s)
                and 0<=s[0]<s[1]<=at and abs(s[1]-base[1])<=3 and abs(s[0]-base[0])>=12]
    if not candidates:return base,[]
    options=sorted({tuple(base),*map(tuple,candidates)},reverse=True)
    chosen=options[0];steps=[]
    for new in options[1:]:
        l,r=new[0],chosen[0];end=min(new[1],chosen[1],at-1)
        if r-l<12 or end-r<8:continue
        pre=np.array([b['Close'] for b in bars[l:r]])
        core=bars[r:end+1]
        a,z=np.quantile([b['Close'] for b in core],[.1,.9])
        unit=np.median([b['High']-b['Low'] for b in core])
        occupancy=float(np.mean((pre>=a-.5*unit)&(pre<=z+.5*unit)))
        steps.append(dict(add=[l,r-1],right=[r,end],occupancy=occupancy))
        visits=earlier_visits(bars[l:r],core) if retest else []
        steps[-1]['completed_visits']=visits
        if occupancy<.5 and len(visits)<2:break
        chosen=new
    return list(chosen),steps


def run(study,source,d,engine,retest=False):
    meta=read(study/'manifest.json');cells=read(study/'full-visits-cells.json');ds=read(source/'读图行情.json')
    known={r['sha']:{v:{'direction':rec['direction'],'span':rec['span']} for v,rec in r['legacy'].items()}
           for r in read(d/'旧版同结构验核.json')['cells']}
    refs={r['n']:r for r in read(d/'开发父窗监督.json')}
    states={};windows=Counter();stats=defaultdict(Counter)
    bundles={path.stem:joblib.load(path) for path in (d/'组合版全库回放').glob('*.joblib')}
    with ExitStack() as stack:
        workers={}
        for v,root in [('V1',engine/'scan_engine_v1'),('V2',engine)]:
            proc=subprocess.Popen([sys.executable,'-I',str(engine/'scripts/version_score.py'),str(root),v],
                                  stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
            stack.callback(proc.wait);stack.callback(proc.stdin.close);workers[v]=proc
        for m in meta:
            n=m['n'];bundle_key=read(d/f'组合版全库回放/predictions/{n:03}.json')
            at,side=bundle_key['at'],bundle_key['side']
            endpoints={(c['at'],c['side']) for c in cells if c['n']==n}|{(at,side)}
            main=read(d/f'修正后配对/predictions/{n:03}.json');bundle=bundles[bundle_key['profile']]
            assert m['cluster'] not in bundle['train_clusters']
            for i,side in endpoints:
                key=f'{i}_{side}';entry=main['scores'][key];bars=ds[str(n)]['bars'][:i+1]
                prefix={**ds[str(n)],'bars':bars,'cutoff':bars[-1]['time']};sha=fingerprint(prefix)
                assert sha==entry['sha']
                if sha not in known:
                    nodes={}
                    for v,proc in workers.items():
                        legacy=legacy_prediction(proc,dict(dataset=prefix,sha256=sha))
                        card=legacy['card'];dl=card['dl_result']
                        nodes[v]=dict(direction=legacy['direction_requested'] if v=='V1' else card.get('analysis_direction'),
                                      span=[dl.get('structure_start_idx'),dl.get('structure_end_idx')])
                    known[sha]=nodes
                w=entry['control']['window'];base=[w['start'],w['end']] if w else None
                selected,steps=choose(bars,i,base,[rec['span'] for rec in known[sha].values() if rec['direction']==side],retest=retest and side=='long')
                g=bundle_key['given'].get(key,bundle_key['grades']);old=dict(g)
                if selected and selected!=base and steps and side=='long':
                    v=case_features(ds[str(n)],i,side,bundle['features'])
                    assert score_entry(v,bundle)==old
                    g=score_entry(v,bundle,'S' if selected[1]-selected[0]+1>=90 else 'C')
                states[n,key]=dict(base=base,selected=selected,steps=steps,grades=g,original=old,sha=sha)
                ref=refs.get(n)
                if ref and ref['sha']==sha and ref['side']==side:
                    for cohort in ('all', 'probe' if n in (97,159,4,31) else 'outside_probe'):
                        windows[cohort+'_n']+=1
                        windows[cohort+'_base']+=bool(base and hit(base,ref))
                        windows[cohort+'_chosen']+=bool(selected and hit(selected,ref))
            automatic=states[n,f"{bundle_key['at']}_{bundle_key['side']}"]['grades']
            permitted=automatic['dl']=='S' and all(automatic[k] in ('S','A','B') for k in ('pt','lk')) and automatic['sf'] in ('1st','2nd')
            watch=bundle_key['hypothesis'] if permitted and bundle_key['confidence']>=bundle_key['threshold'] else bundle_key['v3']
            stats['all']['exact']+=watch==m['group']
            for c in [c for c in cells if c['n']==n]:
                s=states[n,f"{c['at']}_{c['side']}"];dim=c['dim']
                correct=s['grades'][dim]==c['reference'];was=s['original'][dim]==c['reference']
                for group in ('all',m['split'],dim):
                    stats[group].update(dict(n=1,hit=int(correct),gained=int(correct and not was),lost=int(was and not correct),
                        strict=int(correct and [c['at'],c['side']]==[bundle_key['at'],bundle_key['side']])))
    result_file='争议左段往返回放.json' if retest else '争议左段全库回放.json'
    save(d/result_file,dict(scores=stats,coordinates=windows,entries=[dict(n=n,key=k,**s) for (n,k),s in states.items()]))
    print(dict(stats['all']),windows)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ('study','source','d','engine'):p.add_argument(k,type=Path)
    p.add_argument('--retest',action='store_true')
    a=p.parse_args();run(a.study,a.source,a.d,a.engine,a.retest)
