from collections import Counter, defaultdict
from pathlib import Path
import json

from scripts.v3_benchmark.modular_v5.contracts import Context, digest

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
STUDY = ROOT.parents[1]
SRC = STUDY.parents[1] / 'GT独立判图/20261120_全库复判'
ARMS = ('retest', 'touch_only', 'invalidated', 'open_gap')


def read(path):
    return json.loads(path.read_text())


def seal(path, data):
    data = json.loads(json.dumps(data, ensure_ascii=False))
    if path.exists():
        assert read(path) == data
    else:
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n')


def oriented(bars, side):
    sign = 1 if side == 'long' else -1
    return [(sign*b['Open'], sign*b['Close'],
             sign*b['Low' if sign==1 else 'High'], sign*b['High' if sign==1 else 'Low'],
             b['time'][:10]) for b in bars]


def prior_state(bars, early, boundary):
    date = bars[early][4]
    start = early
    while start and bars[start-1][4] == date:
        start -= 1
    day = bars[start:early+1]
    return dict(start=start, tried=any(b[2] <= boundary <= b[3] for b in day),
                closed_out=bars[early][1]>boundary, high=max(b[3] for b in day),
                close=bars[early][1], edge=boundary)


def inspect(bars, early, edge, late, same):
    if early>=late:
        return None
    op, close, low, high, date = bars[early]
    middle = bars[early+1:late]
    if same:
        if not middle:
            return None
        departure = next((early+1+i for i,b in enumerate(middle) if b[2]>edge),None)
        outer = max(b[3] for b in middle)
        first = op<=edge<close
        touch = bars[late][2]<=edge<bars[late][1]
        new_extreme = bars[late][1]>outer
        ok = first and departure is not None and touch
        return dict(first=first, edge=edge,departure=departure,touch=touch,outer=outer,
                    late_close=bars[late][1],new_extreme=new_extreme,
                    retest=ok and new_extreme,touch_only=ok)
    if date==bars[early+1][4]:
        return None
    state=prior_state(bars,early,edge)
    later=bars[early+1:late+1]
    separated = max(b[3] for b in later)<low
    open_below= later[0][0]<low
    # The relaxed comparator permits a subsequent return but requires the final close to stay below.
    ok = state['tried'] and not state['closed_out'] and open_below and bars[late][1]<low
    return dict(state=state, next_high=later[0][3],next_open=later[0][0],early_low=low,
                post_high=max(b[3] for b in later),invalidated=ok and separated,open_gap=ok)


def main():
    markets=read(SRC/'读图行情.json')
    pools=read(ROOT/'当前定位覆盖与排序复核/sealed_market_choices.json')
    base=read(ROOT/'DL所有足长窗与实际第九十根分开核验/成交量对照逐例实际结果.json')
    output={};sides={}
    for k,p in pools.items():
        ds=markets[k];assert digest(ds)==p['market_sha']
        saved=base[k]; pos=[saved['bar'],saved['direction']]
        assert digest(Context.freeze(ds,*pos).dataset)==saved['entry_sha']
        cache={side:oriented(ds['bars'],side) for side in ('long','short')};sides[k]=cache
        options={a:[] for a in ARMS}
        for rank,idx in enumerate(p['order'],1):
            t,side,price,_=p['coords'][idx]
            sign=1 if side=='long' else -1
            obs=inspect(cache[side],t,sign*price,pos[0],side==pos[1])
            if obs:
                for a in ARMS:
                    if obs.get(a):options[a].append(dict(coord=[t,side],rank=rank,facts=obs))
        output[k]=dict(base=pos,sha=p['market_sha'],options=options,
                       choices={a:v[0]['coord'] if v else pos for a,v in options.items()})
    seal(HERE/'全库独立市场选择.json',output)
    cs=defaultdict(list)
    for c in read(STUDY/'full-visits-cells.json'):cs[c['n']].append(c)
    meta={r['n']:r for r in read(STUDY/'manifest.json')}
    given={r['n']:r for r in read(ROOT/'PT与LK分别修正及联合修正的实际收益/两个入口口径的真实四臂.json')['rows']}
    stats=defaultdict(Counter);rows=[]
    for k,r in output.items():
        n=int(k); m=meta[n];assert m['sha']==r['sha']
        b=base[k];refs={(c['at'],c['side'],c['input_sha']) for c in cs[n]}
        old_clock=(b['bar'],b['direction'],b['entry_sha'])
        old_ok=refs=={old_clock}
        old_exact=old_ok and all(b['grades'][c['dim']]==c['reference'] for c in cs[n])
        for arm,choice in r['choices'].items():
            changed=choice!=r['base']
            sha=digest(Context.freeze(markets[k],*choice).dataset) if changed else b['entry_sha']
            clock=tuple([*choice,sha]);aligned=refs=={clock}
            if not changed:exact=old_exact
            elif not aligned:exact=False
            else:
                ref=given[n]
                assert list(clock)==ref['clock']
                exact=not ref['arms']['给可达入口']['无干预']['wrong']
            flags=dict(switched=changed,aligned=aligned,exact=exact,baseline=old_exact,
                       gain=exact and not old_exact,loss=old_exact and not exact,
                       clock_gain=aligned and not old_ok,clock_loss=old_ok and not aligned)
            for s in (m['split'],'all'):stats[f'{s}/{arm}'].update(flags)
            if changed:rows.append(dict(n=n,arm=arm,split=m['split'],old=r['base'],new=choice,sha=sha,**flags))
    known_early={6:236,21:250,100:408,106:416,138:399,163:449,167:472}
    pairs=[]
    for r in read(ROOT/'公共入口_两个已登记结构的回试对象/双区间角色与实际入口对照.json')['rows']:
        n=r['n'];early=known_early[n];late=r['late'];side='long'
        assert digest(read(SRC/f'{n:03}_逐维精读.json'))==r['annotation_sha']
        coord=next(c for c in pools[str(n)]['coords'] if c[:2]==[early,side])
        facts=inspect(sides[str(n)][side],early,coord[2],late,True)
        pairs.append(dict(n=n,early=early,late=late,expected=r['role'],facts=facts))
    states=[]
    for n,t in [(21,299),(34,499),(82,381),(165,275),(6,299),(100,485),(106,494),(138,434),(167,472)]:
        k=str(n);doc=read(SRC/f'{n:03}_逐维精读.json');assert digest(doc)==meta[n]['annotation_sha']
        coord=next((c for c in pools[k]['coords'] if c[:2]==[t,'long']),None)
        facts=prior_state(sides[k]['long'],t,coord[2]) if coord else None
        states.append(dict(n=n,t=t,quote=doc['dn_note'],facts=facts))
    seal(HERE/'整例得失与给定动作角色.json',dict(stats=stats,changes=rows,pairs=pairs,states=states))
    for k,v in stats.items():print(k,dict(v))
    for a in ARMS:print(a,[(r['n'],r['new'],'+' if r['gain'] else '-') for r in rows if r['arm']==a and (r['gain'] or r['loss'])])
    print('known',[(r['n'],r['expected'],r['facts']['retest']) for r in pairs])
    print('states',[(r['n'],(r['facts']['tried'],r['facts']['closed_out']) if r['facts'] else None) for r in states])
if __name__=='__main__':main()
