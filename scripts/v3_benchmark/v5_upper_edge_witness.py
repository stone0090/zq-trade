"""Check three completed upper-edge reactions before allowing a statistical downgrade."""
import argparse
from collections import Counter,defaultdict
from pathlib import Path

import numpy as np
from scipy.signal import find_peaks
from evaluate_v3_frozen import LABELS,analyze,fingerprint,read,save
from v3_entry_events import RATED,measure_entry


def verified_reactions(data,key):
    at,side=key.split('_');at=int(at)
    if side!='long':
        return None
    bars=data['bars'][:at+1]
    prefix={**data,'bars':bars,'cutoff':bars[-1]['time']}
    main=analyze(dict(dataset=prefix,sha256=fingerprint(prefix)),side)['structure']['main']
    first=len(bars)-int(measure_entry(bars,side)['proposal_bars'])
    if not main or first<=main[0]:
        return None
    start,end=main[0],min(first-1, main[1])
    if end-start<6:
        return None
    h,l,c=np.array([[b[k] for b in bars[start:end+1]] for k in ('High','Low','Close')])
    unit=max(float(np.median(h-l)),1.e-8)
    peaks=find_peaks(h,prominence=unit)[0]
    upper=np.quantile(c,.75)
    reached=max(b['High'] for b in bars[first:]); choices=[]
    for top in h[peaks]:
        low,high=top-unit/2,top+unit/2
        if top<upper or low>reached:continue
        previous=np.flatnonzero(c>high)
        last=int(previous[-1]) if len(previous) else -1
        sequence=[];visits=[i for i in peaks if i>last and low<=h[i]<=high]
        for i in visits:
            if not sequence:
                sequence.append(int(i))
                continue
            j=sequence[-1]
            if np.any(h[j+1:i]<low) and min(l[j:i+1])<=low-2*unit:
                sequence.append(int(i))
            elif h[i]>h[j]:
                sequence[-1]=int(i)
        if len(sequence)<3:continue
        j=sequence[-1]
        if not np.any(h[j+1:]<low) or min(l[j:])>low-2*unit:continue
        choices.append(dict(band=[float(low),float(high)],pivots=[i+start for i in sequence],
                            launch=first,parent=[start,end]))
    return max(choices,key=lambda w:(len(w['pivots']),w['pivots'][-1]),default=None)


def run(study,source,trial):
    dest=trial/'父结构独立退离与前置否决'
    markets=read(source/'读图行情.json');meta=read(study/'manifest.json')
    baseline={r['n']:r for r in read(trial/'释放可评与止步/前置断层同窗回放.json')['rows']}
    prior=read(trial/'释放可评与止步/断层单路行情结果.json')
    mixed={r['n']:r for r in read(dest/'内层折外选价后整库分级.json')['rows'] if r['arm']=='level_and_market/corroborated'}
    cells=read(study/'full-visits-cells.json');stops=read(trial/'按实段学习末端质量/前置否决的同窗审计.json')['rows']
    cal={m['cluster'] for m in meta if m['n'] in (7,17)}
    hard={r['n'] for r in read(trial/'完整性与分层.json')['cases'] if r['hard']}
    rows=[];stats=defaultdict(Counter)
    for m in meta:
        n=m['n'];ds=markets[str(n)];assert fingerprint(ds)==m['sha']
        old=baseline[n]; v=mixed[n]; ak=old['auto']; results={};witness={}
        for k,g in v['grades'].items():
            orig=old['values'][k]['paired'];g=g.copy()
            if orig['pt']=='A' and g['pt']=='B':
                proof=verified_reactions(ds,k);witness[k]=proof
                if proof: g['pt']='A'
            results[k]=g
        for arm,dec in [('base',{k:x['paired'] for k,x in old['values'].items()}),('calibrated',v['grades']),('confirmed',results)]:
            pred=prior[str(n)]['research_horizon']
            if pred==LABELS['week'] and old['values'][ak]['paired']['pt']!='B' and dec[ak]['pt']=='B':
                pred=LABELS['fortnight']
            rows.append(dict(n=n,arm=arm,auto=ak,grades=dec,witness=witness,pred=pred))
            for scope in ['all',m['split']]+(['outside'] if m['cluster'] not in cal else [])+(['hard'] if n in hard else []):
                st=stats[arm+'/'+scope]
                st.update(n=1,horizon=int(pred==m['group']),miss=int(pred==LABELS['other']!=m['group']),
                          false=int(m['group']==LABELS['other']!=pred))
                for c in cells:
                    if c['n']!=n:continue
                    k=f"{c['at']}_{c['side']}";g=dec[k][c['dim']];hit=g==c['reference']
                    st.update(cells=1,hit=int(hit),strict=int(hit and k==ak))
                    if c['dim']=='pt':st['PT_'+c['reference']]+=hit
                for x in stops:
                    if x['n']==n:st['over']+=sum(dec[x['key']][d] in RATED for d in x['blocked'])
    save(dest/'三次上沿退离整库回放.json',dict(rows=rows,stats=stats))
    print([(k,x['horizon'],x['hit'],x['strict'],x['PT_A'],x['PT_B'],x['over']) for k,x in stats.items()])


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for n in ('study','source','trial'):p.add_argument(n,type=Path)
    run(**vars(p.parse_args()))
