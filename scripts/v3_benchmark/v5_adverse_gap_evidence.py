"""Test an unresolved opposite full-price gap before launch as a marginal SF veto witness."""
import argparse
from collections import Counter,defaultdict
from pathlib import Path

import numpy as np
from evaluate_v3_frozen import LABELS,fingerprint,read,save
from v3_entry_events import RATED,measure_entry


def unresolved_gap(bars,side):
    end=len(bars)-int(measure_entry(bars,side)['proposal_bars'])
    sign=1 if side=='long' else -1
    o,h,l,c=(sign*np.array([r[k] for r in bars[:end]]) for k in
             ('Open','High' if sign==1 else 'Low','Low' if sign==1 else 'High','Close'))
    for i in range(end-1,max(32,end-24)-1,-1):
        scale=max(float(np.median(h[i-32:i]-l[i-32:i])),1e-8)
        if h[i]<l[i-1] and o[i]<c[i-1]-scale and max(c[i:])<c[i-1]:
            return dict(at=i,previous_close=float(c[i-1]*sign),opened=float(o[i]*sign),
                        separation=float(l[i-1]-h[i]),unit=scale,launch=end,
                        closest_close=float(max(c[i:])*sign))
    return None


def run(study,source,trial):
    folder=trial/'释放可评与止步'
    ds=read(source/'读图行情.json')
    meta=read(study/'manifest.json')
    previous={int(n):v for n,v in read(trial/'动能实体与回吐/纯行情单路结果.json').items()}
    paired={(r['n'],r['arm']):r for r in read(folder/'止步代价配对.json')['rows']}
    controls={(r['n'],r['key']):r['grades']['previous']
              for r in read(trial/'按实段学习末端质量/全库级联回放.json')['rows']}
    audit=read(trial/'按实段学习末端质量/前置否决的同窗审计.json')['rows']
    scored=read(study/'full-visits-cells.json')
    stats=defaultdict(Counter);out=[]
    for m in meta:
        n=m['n'];auto=previous[n];market=ds[str(n)]
        assert fingerprint(market)==m['sha']
        f=paired[n,'facts'];w=paired[n,'with_contour'];ak=f['auto'];values={}
        for k,probs in f['grades'].items():
            at,side=k.split('_');g=controls[n,k]
            evidence=unresolved_gap(market['bars'][:int(at)+1],side)
            qualifies=evidence and 'B' in (g['pt'],g['lk']) and g['sf'] in ('1st','2nd')
            closed={**g,**dict.fromkeys(('sf','ty','dn'),'不适用')}
            values[k]=dict(gap=evidence,confidence=[probs['score'],w['grades'][k]['score']],
                           previous=g,physical=closed if qualifies else g,
                           paired=closed if qualifies and min(probs['score'],w['grades'][k]['score'])<.5 else g)
        for arm in ('previous','physical','paired'):
            pred=auto['research_horizon']
            changed=values[ak][arm]!=values[ak]['previous']
            if changed and (auto['recovered'] or auto['horizon_source']=='located_event_to_close'):
                pred=read(study/f'baseline/{n:03}.json')['horizon']
            for scope in ('all',m['split']):
                stat=stats[arm+'/'+scope]
                stat.update(charts=1,horizon=int(pred==m['group']),false=int(m['group']==LABELS['other']!=pred),
                            missed=int(pred==LABELS['other']!=m['group']))
                for c in scored:
                    if c['n']!=n:continue
                    k=f"{c['at']}_{c['side']}";hit=values[k][arm][c['dim']]==c['reference']
                    stat.update(cells=1,hit=int(hit),strict=int(hit and k==ak))
                for row in audit:
                    if row['n']!=n:continue
                    stat.update(over=sum(values[row['key']][arm][d] in RATED for d in row['blocked']))
        out.append(dict(n=n,symbol=m['symbol'],auto=ak,values=values))
    assert stats['previous/all']['hit']==419 and stats['previous/all']['over']==150
    save(folder/'前置断层同窗回放.json',dict(stats=stats,rows=out))
    print({k:dict(v) for k,v in stats.items() if k.endswith('/all')})


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for k in ('study','source','trial'):p.add_argument(k,type=Path)
    run(**vars(p.parse_args()))
