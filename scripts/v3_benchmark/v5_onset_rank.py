"""Supervise an onset ranking only with documented positive and rejected boundaries."""
import argparse
from collections import defaultdict,Counter
from pathlib import Path

import numpy as np
from scipy.signal import find_peaks
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from evaluate_v3_frozen import fingerprint,read,save
from v3_entry_events import gated,measure_entry
from v5_parent_trial import opportunity


def arrays(bars,side):
    sign=1 if side=='long' else -1
    keys=('Open','High','Low','Close') if sign==1 else ('Open','Low','High','Close')
    return [sign*np.array([r[k] for r in bars]) for k in keys]


def descriptors(data,start,end):
    o,h,l,c=data
    if start<6 or end-start<8:return None
    unit=max(float(np.median((h-l)[max(0,end-60):end+1])),1e-8)
    before=c[max(0,start-16):start]
    after=c[start:min(start+16,end+1)]
    middle=c[start:end+1]
    floor,roof=np.quantile(middle,[.08,.92])
    width=max(roof-floor,unit)
    a,b=np.quantile(before,[.15,.85]); x,y=np.quantile(after,[.15,.85])
    turn=int(np.argmax(abs(after-after[0])))
    q=np.quantile(middle,[.2,.5,.8]);prior=c[start-6:start]
    tails=np.array_split(middle,3)
    bins=[np.quantile(t,[.15,.85]) for t in tails]
    overlap=max(0,min(t[1] for t in bins)-max(t[0] for t in bins))/width
    return np.array([
        abs(np.median(before)-np.median(after))/unit,
        max(0,min(b,y)-max(a,x))/max(b-a,y-x,unit),
        np.mean((before<floor)|(before>roof)),np.mean((after<floor)|(after>roof)),
        (np.median(before)-floor)/width,(np.median(after)-floor)/width,
        (c[start]-floor)/width,(h[start]-roof)/width,(l[start]-floor)/width,
        abs(o[start]-c[start-1])/unit,(c[start]-o[start])/unit,
        (c[start]-prior[0])/unit,(after[turn]-after[0])/unit,
        float((c[start]-prior[0])*(after[turn]-after[0])<0),
        sum(abs(np.diff(before)))/max(np.ptp(before),unit),
        np.mean(abs(middle[len(after):]-c[start])<unit) if len(middle)>len(after) else 0,
        (np.median(tails[2])-np.median(tails[0]))/width,
        (np.median(tails[1])-q[1])/width,overlap,
        *[(v[1]-v[0])/width for v in bins]])


def raw_candidates(bars,side,existing):
    data=arrays(bars,side)
    o,h,l,c=data
    at=len(bars)-1
    step=int(measure_entry(bars,side)['proposal_bars'])
    end=at-step
    first=max(16,end-300)
    unit=max(float(np.median((h-l)[end-60:end])),1e-8)
    starts={v['start'] for v in existing}
    for values in (h,-l):
        peaks=find_peaks(values[first:end],prominence=unit,distance=4)[0]+first
        starts.update(map(int,peaks))
    jumps=np.flatnonzero(np.abs(o[1:]-c[:-1])>unit)+1
    starts.update(int(j) for j in jumps if first<=j<end-8)
    result=[]
    for start in sorted(starts):
        v=descriptors(data,start,end)
        if v is not None:
            result.append(([start,end],v))
    return result


def run(source,study,directory,base,out):
    ds=read(source/'读图行情.json')
    manifest=read(study/'manifest.json')
    refs={r['n']:r for r in read(directory/'开发父窗监督.json')}
    negative=defaultdict(list)
    for line in (directory/'开发父窗明确反例.txt').read_text().splitlines():
        if line and not line.startswith('#'):
            n,start=map(int,line.split())
            assert str(start) in refs[n]['note']
            negative[n].append(start)
    labeled=[]
    for n,ref in refs.items():
        assert fingerprint(read(source/f'{n:03}_逐维精读.json'))==ref['annotation_sha']
        bars=ds[str(n)]['bars'][:ref['at']+1]
        assert fingerprint({**ds[str(n)],'bars':bars,'cutoff':bars[-1]['time']})==ref['sha']
        data=arrays(bars,ref['side'])
        for start in [ref['start'],*negative[n]]:
            z=descriptors(data,start,ref['end'])
            if z is not None:labeled.append((ref['cluster'],z,start==ref['start']))
    profiles={p.stem:set(read(p)['train_clusters']) for p in (study/'profiles-visits').glob('*.json')}
    models={}
    for name,clusters in profiles.items():
        x,y=zip(*[(v,target) for cluster,v,target in labeled if cluster in clusters])
        models[name]=make_pipeline(StandardScaler(),LogisticRegression(C=.2,class_weight='balanced',max_iter=500)).fit(x,y)
    events=read(study/'learned-events.json')
    all_cells=read(study/'full-visits-cells.json')
    counts=Counter()
    system={}
    for m in manifest:
        n=m['n'];ds0=ds[str(n)];case=read(base/'predictions'/f'{n:03}.json')
        profile=events[str(n)]['profile']; assert m['cluster'] not in profiles[profile]
        system[n]={}
        save_rows={}
        for k,e in case['scores'].items():
            bars=ds0['bars'][:e['at']+1];options=raw_candidates(bars,e['side'],e['candidates'])
            ranked=[]
            if options and e['side']=='long':
                probs=models[profile].predict_proba([v for _,v in options])[:,1]
                for idx in np.argsort(-probs,kind='stable'):
                    span=options[idx][0]
                    if all(abs(span[0]-r[0])>=5 for r in ranked):
                        ranked.append(span)
                    if len(ranked)==3:break
            gr=dict(e['raw'])
            if ranked:
                lo,hi=ranked[0];gr['dl']='S' if hi-lo+1>=90 else 'C'
            grade=gated(gr)
            system[n][k]={'rank':{'grades':grade}}
            save_rows[k]=dict(sha=e['sha'],pool=[span for span,_ in options],ranked=ranked,grades=grade)
            ref=refs.get(n)
            if ref and (e['side'],e['at'])==(ref['side'],ref['at']):
                def hit(pair):
                    a,b=pair;x,y=ref['start'],ref['end']
                    return abs(a-x)<=3 and abs(b-y)<=3 and (b-a+1>=90)==(y-x+1>=90)
                counts['coordinates']+=1
                counts['pool']+=any(hit(pair) for pair,_ in options)
                counts['top3']+=any(hit(pair) for pair in ranked)
                counts['top1']+=bool(ranked and hit(ranked[0]))
                counts['exact']+=bool(ranked and ranked[0]==[ref['start'],ref['end']])
        origin=case['origins']['old'];key=f'{origin[0]}_{origin[1]}'
        horizon=opportunity(system[n][key],'rank',ds0,origin)
        counts['horizon']+=horizon==m['group']
        save(out/'predictions'/f'{n:03}.json',dict(input_sha=m['sha'],profile=profile,horizon=horizon,origins=origin,entries=save_rows))
    for c in all_cells:
        n=c['n'];key=f"{c['at']}_{c['side']}"
        is_hit=system[n][key]['rank']['grades'][c['dim']]==c['reference']
        counts['given']+=is_hit
        counts['strict']+=is_hit and events[str(n)]['event'][:2]==[c['at'],c['side']]
    save(out/'score.json',counts)
    print(dict(counts),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    for arg in ('source','study','directory','base','out'):parser.add_argument(arg,type=Path)
    args=parser.parse_args();run(args.source,args.study,args.directory,args.base,args.out)
