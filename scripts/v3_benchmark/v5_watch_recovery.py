"""Does a demonstrably developing structure rescue a distance-vetoed watch?"""
import argparse
from collections import Counter
from pathlib import Path
import re

import numpy as np
from scipy.signal import find_peaks

from evaluate_v3_frozen import classify,LABELS,read,save,fingerprint


def recovery(bars,event):
    at,side,edge,width=event
    rows=bars[at+1:]
    if len(rows)<6:return None
    sign=1 if side=='long' else -1
    high,low,close=(np.array([sign*(r[k]-edge)/width for r in rows])
                    for k in (('High','Low','Close') if sign==1 else ('Low','High','Close')))
    unit=max(float(np.median([(r['High']-r['Low'])/width for r in bars[max(0,at-60):at]])),1e-8)
    visited=np.flatnonzero((low<=.5*unit)&(high>=-.5*unit))
    for i in visited[::-1]:
        tail=close[i+1:]
        if 2<=len(tail)<=8 and min(tail)>=-unit*.5 and max(tail)>unit and abs(close[-1])<=max(2*unit,.55):
            return dict(role='原价带回试后守住',first=at+1+int(i),last=len(bars)-1)
    tail=close[-12:];h=high[-12:];l=low[-12:]
    troughs=find_peaks(-l,prominence=unit*.6,distance=2)[0]
    if (len(troughs)>=2 and min(tail)>0 and np.ptp(tail)<=.40
        and np.ptp(tail[-4:])<np.ptp(tail)*.6 and
        l[troughs[-1]]>=l[troughs[-2]]-unit*.3 and close[-1]>=np.median(tail)):
        return dict(role='上层两次回试后收窄',first=len(bars)-len(tail)+int(troughs[-2]),last=len(bars)-1)
    return None


def run(source,study,trial,out):
    ds=read(source/'读图行情.json')
    manifest=read(study/'manifest.json')
    hard={int(s) for s in re.findall(r'^\| (\d{3}) \[',(study/'机会分档难例27条.md').read_text(),re.M)}
    assert len(hard)==27
    rows=[]
    for r in manifest:
        n=r['n'];data=ds[str(n)];rec=read(trial/'predictions'/f'{n:03}.json')
        assert fingerprint(data)==rec['input_sha']==r['sha']
        origin=rec['origins']['old'];at,side=origin[:2]
        grades=rec['scores'][f'{at}_{side}']['prior']
        normal=classify({d+'_grade':v for d,v in grades.items()})[0]
        if at<len(data['bars'])-1 and normal=='soon':normal='week'
        raw=LABELS[normal];old=rec['horizons']['old']['control']
        evidence=recovery(data['bars'],origin) if old!=raw and normal!='other' else None
        rows.append(dict(n=n,sha=r['sha'],baseline=old,unrestricted=raw,
            tested=raw if evidence else old,evidence=evidence))
    save(out/'predictions.json',rows)
    result={}
    for arm in ('baseline','unrestricted','tested'):
        count=Counter();by_source=Counter();conf=Counter()
        for r,v in zip(manifest,rows):
            actual=r['group'];pred=v[arm];hit=actual==pred;prior=v['baseline']==actual
            count['hit']+=hit; count['hard']+=hit and r['n'] in hard
            count['fixed']+=hit and not prior;count['lost']+=prior and not hit
            count['false_watch']+=pred!=LABELS['other'] and actual==LABELS['other']
            count['missed_watch']+=pred==LABELS['other'] and actual!=LABELS['other']
            conf[actual+' → '+pred]+=1
            by_source[r['cluster']]+=int(hit)-int(prior)
        result[arm]=dict(totals=count,confusion=conf,net_by_source=by_source)
        print(arm,dict(count),flush=True)
    save(out/'score.json',result)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    for arg in ('source','study','trial','out'):parser.add_argument(arg,type=Path)
    args=parser.parse_args();run(args.source,args.study,args.trial,args.out)
