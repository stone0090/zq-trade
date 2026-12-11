"""Count lower-level grades issued after an explicitly closed GT path at the same entry."""
import argparse
from collections import Counter,defaultdict
from pathlib import Path

from evaluate_v3_frozen import fingerprint,read,save
from v3_entry_events import DIMS,RATED


def stop(document):
    g={d:document[d+'_grade'] for d in DIMS}
    if g['dl']=='C':
        return 'dl',DIMS[1:],['dl']
    if g['dl']!='S':
        return None,(),[]
    if 'C' in (g['pt'],g['lk']):
        return 'platform',DIMS[3:],['dl']+[d for d in ('pt','lk') if g[d]=='C']
    if any(g[d] not in ('S','A','B') for d in ('pt','lk')):
        return None,(),[]
    if g['sf'] in ('不适用','3rd'):
        return 'sf',('ty','dn'),['dl','pt','lk']+(['sf'] if g['sf']=='3rd' else [])
    if g['sf'] in ('1st','2nd') and g['ty'] in ('C','未形成','不适用'):
        return 'ty',('dn',),['dl','pt','lk','sf']+(['ty'] if g['ty']!='不适用' else [])
    return None,(),[]


def run(study,source,trial):
    folder=trial/'按实段学习末端质量'
    meta=read(study/'manifest.json')
    cells={(c['n'],c['dim']):c for c in read(study/'full-visits-cells.json')}
    base={(v['n'],v['key']):v for v in read(folder/'全库级联回放.json')['rows']}
    changed={(v['n'],v['key']):v for v in read(folder/'按根数间隔放行.json')['changes']}
    stats=defaultdict(Counter);detail=[];excluded=[]
    for m in meta:
        n=m['n'];doc=read(source/f'{n:03}_逐维精读.json')
        assert fingerprint(doc)==m['annotation_sha']
        first,lower,needed=stop(doc)
        if not first:
            continue
        anchor=cells[n,'dl']
        key=f"{anchor['at']}_{anchor['side']}"
        if any((n,d) not in cells or cells[n,d]['input_sha']!=anchor['input_sha'] or
               cells[n,d]['side']!=anchor['side'] for d in needed):
            excluded.append(n)
            continue
        entry=base[n,key]
        prior=entry['grades']['previous']
        proposed=changed.get((n,key),{}).get('result',prior)
        blocked=[d for d in lower if doc[d+'_grade']=='不适用']
        if not blocked:
            continue
        report={}
        for arm,grades in [('current',prior),('reopen',proposed)]:
            violations=[d for d in blocked if grades[d] in RATED]
            report[arm]=violations
            for scope in ['all',first,m['split']]+(['automatic_same_clock'] if entry['auto'] else []):
                stats[arm+'/'+scope].update(cases=1,slots=len(blocked),over=len(violations),
                                           affected=int(bool(violations)))
        detail.append(dict(n=n,symbol=m['symbol'],key=key,auto=entry['auto'],first=first,blocked=blocked,
                           issued=report,extra=sorted(set(report['reopen'])-set(report['current']))))
    save(folder/'前置否决的同窗审计.json',dict(stats=stats,excluded=excluded,rows=detail))
    print({k:dict(v) for k,v in stats.items() if k.endswith(('/all','/automatic_same_clock'))})
    print([(r['symbol'],r['first'],r['extra']) for r in detail if r['extra']])


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ('study','source','trial'):p.add_argument(k,type=Path)
    run(**vars(p.parse_args()))
