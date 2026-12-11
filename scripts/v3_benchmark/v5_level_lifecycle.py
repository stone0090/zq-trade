"""Follow the same legacy price level between a historical entry and frozen close."""
import argparse
from collections import Counter, defaultdict
from contextlib import ExitStack
from pathlib import Path
import subprocess
import sys

import numpy as np
from evaluate_v3_frozen import LABELS,fingerprint,read,save
from v5_conditional_watch import fit_binary,probability
from v5_fusion import legacy_prediction
from v5_observation_path import evidence


def slim(result,version):
    card=result['card']
    bands=card['pt_result'] or {}
    def price(role):
        lo,hi=(bands.get(role+'_zone_'+edge) for edge in ('low','high'))
        if lo and hi and 0<lo<=hi:
            return [lo,hi]
    dl=card['dl_result'] or {}
    return dict(side=result['direction_requested'] if version=='V1' else card.get('analysis_direction'),
                span=[dl.get('structure_start_idx'),dl.get('structure_end_idx')],
                resistance=price('resistance'),support=price('support'),grades=result['grades'])


def overlap(a,b):
    return bool(a and b and max(a[0],b[0])<=min(a[1],b[1]))


def path_facts(bars,at,side,early,last):
    role,other=('resistance','support') if side=='long' else ('support','resistance')
    b=early[role]
    empty=[0.]*11
    if not b or early['side']!=side:
        return empty,False
    same=last['side']==side
    active=same and overlap(b,last[role])
    reversed_role=same and overlap(b,last[other])
    spans=early['span']+last['span']
    same_parent=all(isinstance(i,int) and i>=0 for i in spans) and overlap(early['span'],last['span'])
    low,high=b if side=='long' else (-b[1],-b[0])
    sign=1 if side=='long' else -1
    close=np.array([r['Close']*sign for r in bars[at:]])
    h=np.array([r['High' if sign==1 else 'Low']*sign for r in bars[at:]])
    l=np.array([r['Low' if sign==1 else 'High']*sign for r in bars[at:]])
    unit=max(np.median([r['High']-r['Low'] for r in bars[max(0,at-64):at]]),1e-8)
    over=np.flatnonzero(close>high)
    ret=np.flatnonzero((h>=low)&(l<=high)&(np.arange(len(close))>(over[0] if len(over) else len(close))))
    values=[1.,same,active,reversed_role,same_parent,len(over)>0,len(ret)>0,
            bool(len(ret) and close[ret[-1]]>=low),(close[-1]-high)/unit,
            (max(h)-close[-1])/unit,(len(close)-ret[-1])/len(close) if len(ret) else 1.]
    return list(map(float,values)),bool(active or reversed_role)


def collect(study,source,trial,engine):
    dest=trial/'旧平台到末根'
    market=read(source/'读图行情.json')
    manifest=read(study/'manifest.json')
    cells={c['n']:c for c in read(study/'full-visits-cells.json') if c['dim']=='dl'}
    existing={r['n']:r for r in read(trial/'整理中断与承接/原始行情分档回放/三种定位逐例实跑.json')
              if r['arm']=='previous'}
    cache_dir=dest/'旧版价格回执'
    cache_dir.mkdir(exist_ok=True)
    records=[]
    with ExitStack() as stack:
        workers={}
        for name,root in [('V1',engine/'scan_engine_v1'),('V2',engine)]:
            process=subprocess.Popen([sys.executable,'-I',str(engine/'scripts/version_score.py'),str(root),name],
                                     stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
            stack.callback(process.wait)
            stack.callback(process.stdin.close)
            workers[name]=process
        for m in manifest:
            n=m['n']
            ds=market[str(n)]
            assert fingerprint(ds)==m['sha']
            c,old=cells[n],existing[n]
            end=len(ds['bars'])-1
            cache={}
            for at in sorted({c['at'],old['bar'],end}):
                bars=ds['bars'][:at+1]
                frozen=ds if at==end else {**ds,'bars':bars,'cutoff':bars[-1]['time']}
                sha=fingerprint(frozen)
                if at==c['at']:assert sha==c['input_sha']
                if at==old['bar']:assert sha==old['entry_sha']
                file=cache_dir/f'{sha}.json'
                if not file.exists():
                    snapshot=dict(dataset=frozen,sha256=sha)
                    payload={v:slim(legacy_prediction(proc,snapshot),v) for v,proc in workers.items()}
                    save(file,dict(sha=sha,payload=payload))
                receipt=read(file)
                assert receipt['sha']==sha
                cache[at]=receipt['payload']
            record=dict(**m,previous=old['research_horizon'],grades=old['grades'],profile=old['profile'])
            for view,at,side in [('given',c['at'],c['side']),('automatic',old['bar'],old['direction'])]:
                path=[];linked=False
                for v in workers:
                    values,matched=path_facts(ds['bars'],at,side,cache[at][v],cache[end][v])
                    path.extend(values);linked|=matched
                record[view]=dict(at=at,side=side,plain=evidence(ds['bars'],at,side)[-17:],
                                  legacy=path,linked=linked)
            records.append(record)
    save(dest/'两时点绑定.json',records)
    return records


def run(study,source,trial,engine):
    dest=trial/'旧平台到末根'
    records=collect(study,source,trial,engine)
    none,week,two=LABELS['other'],LABELS['week'],LABELS['fortnight']
    hard={r['n'] for r in read(trial/'完整性与分层.json')['cases'] if r['hard']}
    stats=defaultdict(Counter);rows=[]
    for file in (study/'profiles-visits').glob('*.json'):
        groups=set(read(file)['train_clusters'])
        train=[r for r in records if r['cluster'] in groups and r['split']=='development']
        for arm in ('plain','both'):
            def features(view):
                return view['plain']+(view['legacy'] if arm=='both' else [])
            x=[features(r['given']) for r in train]
            watch=fit_binary(x,[r['group']!=none for r in train])
            timed=[(v,r) for v,r in zip(x,train) if r['group'] in (week,two)]
            pace=fit_binary([v for v,_ in timed],[r['group']==two for _,r in timed])
            for r in records:
                if r['profile']!=file.stem:continue
                assert r['cluster'] not in groups
                v=r['automatic'];x=features(v);g=r['grades']
                ok=g['dl']=='S' and all(g[d] in ('S','A','B') for d in ('pt','lk')) and g['sf'] in ('1st','2nd')
                pred=r['previous'];p=probability(watch,x);q=probability(pace,x)
                if pred==none and v['linked'] and ok and p>=.5:
                    pred=two if q>=.5 or 'B' in (g['pt'],g['lk']) else week
                rows.append(dict(n=r['n'],arm=arm,profile=file.stem,linked=v['linked'],ok=ok,
                                 old=r['previous'],pred=pred,actual=r['group'],watch=p,pace=q))
                for k in ['all',r['split']]+(['hard'] if r['n'] in hard else []):
                    stats[arm+'/'+k].update(n=1,linked=int(v['linked']),hit=int(pred==r['group']),
                        lost=int(pred!=r['group']==r['previous']),gain=int(pred==r['group']!=r['previous']),
                        missed=int(pred==none!=r['group']),false=int(r['group']==none!=pred))
    save(dest/'机会四档回放.json',dict(scores=stats,rows=rows))
    print(dict(stats))


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    for n in ('study','source','trial','engine'):parser.add_argument(n,type=Path)
    run(**vars(parser.parse_args()))
