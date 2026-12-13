"""Propose separate PT edges from swing tips and settlement bodies."""
from collections import Counter
from pathlib import Path
from statistics import median
import runpy

HERE=Path(__file__).resolve().parent
NIGHT=HERE.parents[1]
prior=runpy.run_path(str(HERE/'开发验收.py'))
scope=prior['scope']; measure=prior['measure']; normalize=prior['normalize']
current=prior['current']; readout=prior['readout']
from scipy.signal import find_peaks

INPUT=NIGHT/'PT分档230/行情事实'
NAMED=NIGHT/'PT技术验证/development-原注具名反应扩围验收.json'
RULES=('swing_edges','fill_missing_witness')


def market_pool(prices,side):
    rows=normalize(prices,side)
    unit=median(b['High']-b['Low'] for b in rows[-64:])
    if unit<=0 or len(rows)<7:
        return rows,unit,[]
    tops=[q['High'] for q in rows]
    p,_=find_peaks(tops,prominence=unit)
    # A first-bar test needs an observable retreat, and a last-bar peak
    # cannot serve as a completed intrawindow reaction.
    peaks=sorted({*map(int,p),*( [0] if tops[0]>tops[1] and min(tops[1:])<=tops[0]-unit else [])})
    closes=sorted(q['Close'] for q in rows)
    frontier=closes[3*len(closes)//4]
    pool=[]
    scale=1 if side=='long' else -1
    eps=unit*1e-8
    for tip in sorted({tops[i] for i in peaks if tops[i]>=frontier}):
        around=[i for i in peaks if tip<=tops[i]<=tip+unit]
        if len(around)<3:
            continue
        # Test edge is anchored to actual swing tips. The release edge
        # is anchored separately to bodies in that local quote cluster.
        outer={tip,*(max(rows[i]['Open'],rows[i]['Close'],tip) for i in around)}
        for release in sorted(v for v in outer if v<=tip+unit):
            result=measure(rows,(tip,release),unit)
            events=current(result)
            if len(events)<3:
                continue
            recent=events[-3:]
            # At least three closely quoted turning points must support
            # the picked band, without an isolated high setting the edge.
            if any(not tip-eps<=tops[e['peak']]<=tip+unit+eps for e in recent):
                continue
            depth=min((tops[e['peak']]-rows[e['away']]['Close'])/unit for e in recent)
            dispersion=max(tops[e['peak']] for e in recent)-min(tops[e['peak']] for e in recent)
            if depth<=0:
                continue
            pool.append(dict(band=sorted((tip*scale,release*scale)),reach=tip,close_edge=release,
                settled=recent[-1]['away'],events=recent,weakest_retreat=depth,
                dispersion=dispersion/unit,
                last_gap=abs(tip-rows[-1]['Close'])/unit))
    return rows,unit,pool


def select(prices,side,incumbent):
    rows,unit,pool=market_pool(prices,side)
    sign=1 if side=='long' else -1
    old=sorted(sign*k for k in incumbent)
    before=current(measure(rows,old,unit)) if unit>0 else []
    if not pool:
        return dict(old_count=len(before),observed_candidates=0,offered={})
    # Quote proximity to the latest prelaunch settlement picks between
    # already-proved working objects. Time and shape only break ties.
    top=max(pool,key=lambda c:(-c['last_gap'],c['settled'],c['weakest_retreat'],-c['dispersion']))
    picked={'swing_edges':top}
    if len(before)<3:
        picked['fill_missing_witness']=top
    return dict(old_count=len(before),observed_candidates=len(pool),offered=picked)


def run():
    rows=scope.load_split('development')
    source=runpy.run_path(str(NIGHT/'100_浅退回作为逐根事实验收.py'))['b']
    refs={r['id']:r for _,r in source.configure('development')[0]}
    names={r['id']:readout['names']['normalized_groups'](r['witness_sets'])
           for r in scope.read(NAMED)['rows']}
    proposals={}
    groups={k:Counter() for k in ('baseline',*RULES)}
    for row in rows:
        ident=row['id']
        f=scope.read(INPUT/'development'/(ident+'.json'))
        old=f['prediction']
        r=f['reading']
        if not r or old['grades']['dl']!='S' or old['grades']['pt'] not in ('A','B'):
            continue
        market=row['dataset']
        assert f['input_sha']==scope.scope.digest(market)
        a,z=r['prelaunch']
        point=(old['bar'],old['direction'],old['entry_sha'])
        assert z<point[0]
        changes=select(market['bars'][a:z+1],point[1],r['band'])
        proposals[ident]=changes
        truth=refs.get(ident)
        for mode,tally in groups.items():
            alt=changes['offered'].get(mode)
            band=alt['band'] if alt else r['band']
            tally.update(n=1,proposal=bool(alt))
            if not truth or (truth['at'],truth['side'],truth['prefix_sha'])!=point:
                continue
            registered=names.get(ident,[])
            market_named=readout['proof'](market,point[:2],band,[a,z],registered) if registered else None
            known_center=any(lo<=sum(band)/2<=hi for lo,hi in truth['bands'])
            if truth['grade']=='C':
                tally.update(negative=1,changed_C=bool(alt))
                continue
            tally.update(positive=1,center=known_center,
                         named=len(registered)>0,
                         correct_named=bool(market_named and market_named['same_three_now']),
                         center_and_named=bool(known_center and market_named and market_named['same_three_now']))
            if alt:
                original=readout['proof'](market,point[:2],r['band'],[a,z],registered) if registered else None
                was=bool(original and original['same_three_now'])
                now=bool(market_named and market_named['same_three_now'])
                tally.update(named_gain=now and not was,named_loss=was and not now)
    out=dict(role='development',scope=scope.sha(scope.ACTIVE), code=scope.sha(Path(__file__)),
         source=scope.sha(NAMED), only_market_proposals=True,groups=groups,observations=proposals)
    scope.save_once(HERE/'摆动独立提名开发.json',out)
    for k,v in groups.items():
        print(k,dict(v),flush=True)


if __name__=='__main__':
    run()
