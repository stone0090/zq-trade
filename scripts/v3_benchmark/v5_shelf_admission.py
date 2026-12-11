"""Require a priced, intact four-bar shelf before reopening the TY/DN path."""
import argparse
from collections import Counter,defaultdict
from pathlib import Path

from evaluate_v3_frozen import read,save
from v3_entry_events import measure_entry
from v5_break_and_reclaim import shelf
from v5_onset_rank import arrays


def standard_shelf(bars,side,prior,proposal):
    if prior['ty'] not in ('C','未形成') or prior['sf'] not in ('1st','2nd') or not proposal:
        return None
    if proposal['first'] not in ('A','B') or proposal['first']!=proposal['average']:
        return None
    start,end=proposal['candidates'][0]
    launch=len(bars)-int(measure_entry(bars,side)['proposal_bars'])
    if end-start+1<4 or launch-end-1 not in (0,1):
        return None
    physical=shelf(arrays(bars,side),start,end,launch)
    return physical if physical['damage'] is None else None


def run(study,source,trial):
    directory=trial/'按实段学习末端质量'
    x=read(directory/'全库级联回放.json')
    meta={r['n']:r for r in read(study/'manifest.json')}
    market=read(source/'读图行情.json')
    hard={r['n'] for r in read(trial/'完整性与分层.json')['cases'] if r['hard']}
    scored=read(study/'full-visits-cells.json')
    audit=[];predictions={}
    for r in x['rows']:
        n=r['n'];k=r['key'];at,side=k.split('_')
        old=r['grades']['previous']
        trace=standard_shelf(market[str(n)]['bars'][:int(at)+1],side,old,r.get('proposal'))
        pred=r['grades']['first'] if trace else old
        if trace:
            audit.append(dict(n=n,key=k,auto=r['auto'],symbol=meta[n]['symbol'],evidence=trace,
                              old=old,result=pred))
        predictions[n,k]=(pred,r['auto'])
    stats=defaultdict(Counter)
    for c in scored:
        n=c['n'];k=f"{c['at']}_{c['side']}";d=c['dim']
        predicted,auto=predictions[n,k]
        hit=predicted[d]==c['reference']
        for scope in ['all',meta[n]['split'],d]+(['hard'] if n in hard else []):
            stats[scope].update(n=1,hit=int(hit),strict=int(hit and auto))
    assert stats['all']['n']==601
    save(directory/'按根数间隔放行.json',dict(stats=stats,changes=audit))
    print({k:dict(v) for k,v in stats.items() if k in ('all','ty','dn','validation','hard')})


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ('study','source','trial'):p.add_argument(k,type=Path)
    run(**vars(p.parse_args()))
