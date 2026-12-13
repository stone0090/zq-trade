"""Distinguish a return through PT by a candle body from a wick or just a gap."""
from collections import Counter
from pathlib import Path
from statistics import median
import runpy

HERE=Path(__file__).resolve().parent
TARGET=HERE.parent
PREVIOUS=TARGET/'影线共价/剩余可达性.py'
prior=runpy.run_path(str(PREVIOUS))
source,scope,guard=(prior[k] for k in ('source','scope','guard'))
old_witness=runpy.run_path(str(TARGET/'穿越后恢复/开发验证.py'))['witness']
BASE=prior['CHECK']
normalize=source['normalize']
measure=source['measure']
current=source['current']


def rows(role):
    before=scope.read(BASE)
    assert before['scope']==scope.sha(scope.ACTIVE) and before['checkpoint_improved']
    role_file=TARGET/'影线共价/实际外沿'/(role+'外沿整链.json')
    assert scope.sha(role_file)==before['proof_files'][role]
    changes=scope.read(role_file)['changed']
    for row,p,reading,full in source['rows'](role):
        yield row,changes.get(row['id'],p), None if row['id'] in changes else reading


def physical(bars, edge, unit):
    lo,hi=edge
    eps=max(unit*1e-8,1e-12)
    # A single completed candle traded through the band from beyond back
    # into the range. Its gap before opening and its body are separate facts.
    inside=[i for i,b in enumerate(bars) if i and b['Open']>hi+eps and b['Close']<lo-eps]
    if not inside:
        return None
    returned=inside[-1]
    earlier=current(measure(bars[:returned],edge,unit))
    later=current(measure(bars[returned+1:],edge,unit))
    shifted=[{**e, 'peak':e['peak']+returned+1} for e in later]
    return dict(returned=returned, was_settled=bars[returned-1]['Close']>hi+eps,
                before=[e['peak'] for e in earlier], after=[e['peak'] for e in shifted],
                return_body=[bars[returned]['Open'],bars[returned]['Close']],
                previous_close=bars[returned-1]['Close'])


def evidence(market,p,reading):
    all_bars=market['bars']
    start,end=reading['prelaunch']
    at,side=p['bar'],p['direction']
    assert end<reading['launch']<=at
    bars=normalize(all_bars[start:end+1],side)
    unit=median(q['High']-q['Low'] for q in bars[-64:])
    if unit<=0:
        return None
    s=1 if side=='long' else -1
    lo,hi=sorted(s*q for q in reading['band'])
    mid=(lo+hi)/2
    direct=physical(bars,(lo,hi),unit)
    alternative=[physical(bars,(x,x),unit) for x in (lo,mid,hi)]
    sustained=old_witness(all_bars[:at+1],side,reading)
    def held(event,need):
        return event is not None and len(event['before'])>=need and len(event['after'])<2
    supported=dict(
        whole_three=held(direct,3),
        whole_two=held(direct,2),
        center_three=held(alternative[1],3),
        center_two=held(alternative[1],2),
        all_points_three=all(held(x,3) for x in alternative),
        all_points_two=all(held(x,2) for x in alternative),
    )
    return dict(span=[start,end],direct=direct,points=alternative,sustained=sustained,
                supported=supported,band=reading['band'])


def run():
    counts=Counter()
    records={}
    for row,p,reading in rows('development'):
        if not reading or p['grades']['pt']!='A':
            continue
        target=next((c['reference'] for c in row['reference']['cells']
                if c['dim']=='pt' and guard['point'](p)==(c['at'],c['side'],c['input_sha'])),None)
        d=evidence(row['dataset'],p,reading)
        if not d:
            continue
        counts['eligible/'+str(target)]+=1
        for name,f in d['supported'].items():
            counts[name+'/'+str(target)]+=f
        counts['has_actual_full_body_return/'+str(target)]+=bool(d['direct'])
        counts['old_sustained_return/'+str(target)]+=bool(d['sustained'])
        records[row['id']]=dict(symbol=row['dataset']['symbol'],target=target,evidence=d)
        if target=='B' or any(d['supported'].values()):
            print(row['dataset']['symbol'],target,d['direct'],
                  [k for k,v in d['supported'].items() if v],flush=True)
    scope.save_once(HERE/'开发实体穿回.json',dict(role='development',scope=scope.sha(scope.ACTIVE),
        checkpoint=scope.sha(BASE),source=scope.sha(Path(__file__)),counts=dict(counts),records=records))
    print(dict(sorted(counts.items())),flush=True)


if __name__=='__main__':
    run()
