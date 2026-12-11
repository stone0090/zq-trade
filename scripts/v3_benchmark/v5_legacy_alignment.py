"""Recover each legacy engine's actual direction and chart window on an identical prefix."""
import argparse
import json
import subprocess
import sys
from collections import Counter
from contextlib import ExitStack
from pathlib import Path

from evaluate_v3_frozen import fingerprint,read,save
from v5_fusion import legacy_prediction


def run(study,source,directory,engine):
    cells=read(study/'full-visits-cells.json');market=read(source/'读图行情.json')
    candidate={(r['n'],r['entry']):r['expanded_ty'] for r in read(directory/'同窗监督回放.json')['rows']}
    seen={};results=[];stats=Counter()
    with ExitStack() as stack:
        workers={}
        for ver,root in [('V1',engine/'scan_engine_v1'),('V2',engine)]:
            proc=subprocess.Popen([sys.executable,'-I',str(engine/'scripts/version_score.py'),str(root),ver],
                                  stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
            stack.callback(proc.wait);stack.callback(proc.stdin.close);workers[ver]=proc
        for c in cells:
            if c['dim'] not in ('dl','pt','lk'):continue
            n=c['n'];at=c['at'];side=c['side'];d=c['dim'];key=f'{at}_{side}'
            ds=market[str(n)];frozen={**ds,'bars':ds['bars'][:at+1],'cutoff':ds['bars'][at]['time']}
            current=read(directory/f'修正后配对/predictions/{n:03}.json')['scores'][key]['control']['window']
            saved=read(study/f'V5/features/{n:03}.json')['entries'][key]
            assert fingerprint(frozen)==saved['sha']==c['input_sha']
            args=dict(sha256=saved['sha'],dataset=frozen)
            if saved['sha'] not in seen:
                recovered={}
                for v,proc in workers.items():
                    result=legacy_prediction(proc,args);card=result['card'];dl=card['dl_result']
                    recovered[v]=dict(direction=(result['direction_requested'] if v=='V1' else card.get('analysis_direction')),
                        span=[dl.get('structure_start_idx'),dl.get('structure_end_idx')],grades=result['grades'])
                seen[saved['sha']]=recovered
            row=dict(n=n,entry=key,sha=saved['sha'],dim=d,reference=c['reference'],candidate=candidate[n,key][d],
                     chosen=[current['start'],current['end']] if current else None,legacy={})
            for v,rec in seen[saved['sha']].items():
                raw=rec['grades'][d+'_grade'];assert str(raw)==saved['x'][v+'_'+d+'_grade']
                a,b=rec['span'];signed=rec['direction']==side
                available=current is not None and isinstance(a,int) and isinstance(b,int) and 0<=a<=b<=at
                near=bool(signed and available and abs(a-current['start'])<=3 and abs(b-current['end'])<=3
                          and (b-a+1>=90)==(current['count']>=90))
                exact=bool(signed and available and [a,b]==row['chosen'])
                # A coincident grade cannot prove structural equivalence.
                row['legacy'][v]=dict(direction=rec['direction'],span=[a,b],grade=raw,near=near,exact=exact)
            for mode in ('all','near','exact'):
                choices=[v for v in row['legacy'].values() if mode=='all' or v[mode]]
                stats[d+'_'+mode+'_eligible']+=bool(choices)
                stats[d+'_'+mode+'_rescuable']+=row['candidate']!=c['reference'] and any(v['grade']==c['reference'] for v in choices)
            results.append(row)
    save(directory/'旧版同结构验核.json',dict(scored=len(results),prefixes=len(seen),counts=stats,cells=results))
    print(len(results),len(seen),stats)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for key in ('study','source','directory','engine'):p.add_argument(key,type=Path)
    a=p.parse_args();run(a.study,a.source,a.directory,a.engine)
