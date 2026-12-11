"""Optional isolated V3 replay: frozen market input -> chosen event -> grades and horizon."""
import argparse
import json
import sys
from pathlib import Path
import numpy as np
from evaluate_v3_frozen import LABELS, analyze, classify, fingerprint, read, save, validate_input
from v3_entry_benchmark import features
from v3_entry_events import DIMS, ORDER, STAGES, gated, measure_entry, measure_repeated_tests


def select_event(bars):
    """Locate a recent price departure or use the current end when none stands out."""
    closes=np.array([r['Close'] for r in bars])
    high=np.array([r['High'] for r in bars])
    low=np.array([r['Low'] for r in bars])
    best=None
    for i in range(max(96,len(bars)-40),len(bars)):
        scale=max(float(np.median(high[i-48:i]-low[i-48:i])),1e-9)
        move=closes[i]-closes[i-1]
        side='long' if move>=0 else 'short'
        sign=1 if side=='long' else -1
        edge=float(np.quantile(high[i-90:i],.90) if sign==1 else np.quantile(low[i-90:i],.10))
        width=max(float(np.quantile(high[i-90:i],.9)-np.quantile(low[i-90:i],.1)),scale)
        if abs(move)/scale<1.5 or sign*(closes[i]-edge)<-.25*scale:
            continue
        # Prefer departures across previously contested prices to continuations far outside.
        distance=abs(closes[i-1]-edge)/width
        score=min(abs(move)/scale,6)/(1+4*distance)
        if best is None or score>best[0]:
            best=(score,i,side,edge,width)
    if best:
        return best[1:]
    return len(bars)-1,'auto',None,None


def raw_calibrated(profile, measurements, original):
    x=[measurements[k] for k in profile['features']]
    x.extend((STAGES if d=='sf' else ORDER).get(original[d+'_grade'],-1) for d in DIMS)
    x=np.array(x,dtype=np.float32)
    pred={}
    for dim, forest in profile['dimensions'].items():
        proba=np.zeros(len(forest['classes']))
        for tree in forest['trees']:
            node=0
            while tree['left'][node]>=0:
                goes_left=x[tree['feature'][node]]<=tree['threshold'][node]
                node=tree['left' if goes_left else 'right'][node]
            proba+=tree['probabilities'][node]
        pred[dim]=forest['classes'][int(np.argmax(proba))]
    if max(measurements['v3_count'],*[measurements[f'w{k}_count'] for k in (32,64,96)])<90:
        pred['dl']='C'
    if pred['dn'] in ('S','A') and measurements['body_advance']<=0:
        pred['dn']='待定'
    return pred


def calibrated(profile, measurements, original):
    return gated(raw_calibrated(profile, measurements, original))


def predict(snapshot,profile,side='auto',at=None,selected_event=None):
    ds=validate_input(snapshot)
    bars=ds['bars']
    if len(bars)<96:
        return dict(input_sha=snapshot['sha256'],status='short_history',grades={},horizon=LABELS['other'])
    if selected_event is not None:
        at,side,edge,width=selected_event
        if side not in ('long','short') or not 95<=at<len(bars) or width<=0:
            raise ValueError('Invalid retrieved departure')
    elif at is None:
        at,side,edge,width=select_event(bars)
    else:
        if not 95<=at<len(bars):
            raise ValueError('Entry endpoint outside the supported frozen history')
        edge,width=None,None
    prefix=bars[:at+1]
    entry={**ds,'bars':prefix,'cutoff':prefix[-1]['time']}
    frozen=dict(dataset=entry,sha256=fingerprint(entry))
    base=analyze(frozen,side)
    side=base['direction']
    result=dict(input_sha=snapshot['sha256'],entry_sha=frozen['sha256'],entry_end=at,entry_time=entry['cutoff'],
                side=side,band_reference=edge,original_grades=base['grades'],main=base['structure']['main'],
                notification_eligible=False)
    if side not in ('long','short'):
        return {**result,'status':'direction_unresolved','grades':{},'horizon':LABELS['other']}
    facts,starts=features(prefix,side,base['structure']['main'])
    facts.update(measure_entry(prefix,side))
    if any(k.startswith('visits_') for k in profile['features']):
        facts.update(measure_repeated_tests(prefix,side))
    g=calibrated(profile,facts,base['grades'])
    grade_fields={d+'_grade':s for d,s in g.items()}
    h,reason=classify(grade_fields)
    if at<len(bars)-1 and edge is not None:
        distance=(bars[-1]['Close']-edge)*(1 if side=='long' else -1)/width
        result['final_distance_in_range_widths']=distance
        if not -.38<=distance<=.55:
            h,reason='other','冻结末根已离开所评关键区域'
        elif h=='soon':
            h,reason='week','过去的启动需要本次回踩再确认'
    return {**result,'status':'research_candidate','grades':grade_fields,'horizon':LABELS[h],
            'reason':reason,'candidate_starts':starts}


def benchmark(source,out,locator=False,visits=False):
    ds=read(source/'读图行情.json')
    profiles_dir=out/('profiles-visits' if visits else 'profiles')
    models={p.stem:read(p) for p in sorted(profiles_dir.glob('*.json'))}
    events=read(out/'learned-events.json') if locator else None
    profiles={k:fingerprint(v) for k,v in models.items()}
    arm=('located-watch' if locator else 'event-watch')+('-visits' if visits else '')
    for r in read(out/'manifest.json'):
        # No fitted profile may have seen this sample's group.
        name='development'
        if r['cluster'] in models[name]['train_clusters']:
            choices=[k for k,m in models.items() if k!='development' and r['cluster'] not in m['train_clusters']]
            if len(choices)!=1 or r['split']!='development':
                raise ValueError('Unexpected group overlap')
            name=choices[0]
        e=events[str(r['n'])] if events else None
        if e and (e['input_sha']!=r['sha'] or e['profile']!=name):
            raise ValueError('Locator is bound to a different input or fold')
        pred=predict({'dataset':ds[str(r['n'])],'sha256':r['sha']},models[name],selected_event=e['event'] if e else None)
        save(out/arm/f"{r['n']:03}.json",{**pred,'profile_sha':profiles[name],'profile':name})


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    subs=parser.add_subparsers(dest='action',required=True)
    batch=subs.add_parser('benchmark')
    batch.add_argument('source',type=Path)
    batch.add_argument('output',type=Path)
    batch.add_argument('--locator',action='store_true')
    batch.add_argument('--visits',action='store_true')
    single=subs.add_parser('predict')
    single.add_argument('profile',type=Path)
    single.add_argument('--at',type=int)
    single.add_argument('--side',choices=('long','short','auto'),default='auto')
    args=parser.parse_args()
    if args.action=='benchmark':
        benchmark(args.source,args.output,args.locator,args.visits)
    else:
        print(json.dumps(predict(json.load(sys.stdin),read(args.profile),args.side,args.at),ensure_ascii=False))
