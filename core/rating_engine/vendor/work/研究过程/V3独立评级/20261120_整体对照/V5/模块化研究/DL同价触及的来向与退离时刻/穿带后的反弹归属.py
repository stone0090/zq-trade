from collections import Counter,defaultdict
from pathlib import Path
import sys,json
from 时序与整例核对 import here,root,old,read,SRC,STUDY
from 逐次确认 import visits
sys.path.insert(0,str(root/'DL第一次止跌与反弹的顺序'))
from 事件核查 import rebound


def decide(bars,start,late,end,band,side):
    floor,confirm=rebound(bars,start,end)
    prior=None if floor is None else floor<late
    result=dict(pivot=floor,confirm=confirm,prior=prior,order=prior,touch=prior,band=band,
                crossing=None,retest=None,reclaim=None,touched=None)
    if not band or prior is not True:
        return result
    events=visits(bars,band,late-1,side)
    passed=[ev for ev in events if ev['arrival']==1 and ev['exit']==-1 and ev['last']>=start]
    if not passed:
        return result
    last=passed[-1]['confirmed']
    result['crossing']=last
    result['touched']=next((v['start'] for v in events if v['start']>last),None)
    result['retest']=next((v['confirmed'] for v in events if v['start']>last and v['arrival']==-1 and v['exit']==-1),None)
    result['reclaim']=next((k for k in range(last+1,late) if bars[k]['Close']>band[1]),None)
    result['order']=result['reclaim'] is not None or result['retest'] is not None
    result['touch']=result['touched'] is not None
    return result


def run():
    market=read(SRC/'读图行情.json')
    pairs=read(here/'触价来向逐对与自动结果.json')['pairs']
    marks=read(root/'DL第一次止跌与反弹的顺序/登记位置与归属.json')['rows']
    matched=read(root/'DL两窗判据的无行情对照/等长异源反例.json')
    prev=read(old/'原注价层与自动否决.json')['auto']
    base=read(root/'公共入口_早次穿出后返回旧价带/实际自动全库.json')
    branch=read(old/'触价保护隔离支线182例.json')
    meta={r['n']:r for r in read(STUDY/'manifest.json')}
    cache=read(root/'DL同价带跨九十根证据/market_facts.json')
    cells=defaultdict(dict)
    for c in read(STUDY/'full-visits-cells.json'):cells[c['n']][c['dim']]=c
    saved={(r['n'],r['start'],r['late']):r for r in marks}
    stats=defaultdict(Counter);rows=[];values={}
    for r in pairs:
        n,e,l=r['n'],r['early'],r['late']
        a=saved[n,e,l];band=r['arms']['machine/wick']['band']
        z=decide(market[str(n)]['bars'],e,l,a['end'],band,cells[n]['dl']['side'])
        assert (z['prior'],z['pivot'],z['confirm'])==(a['decision'],a['pivot'],a['confirmed'])
        for arm in ('prior','order','touch'):
            for split in ('all',r['split']):
                k='/'.join(('pair',arm,split,'keep' if r['truth'] else 'drop'))
                stats[k].update(n=1,correct=int(z[arm]==r['truth']),missing_band=int(not band),
                                changed=int(z[arm]!=z['prior']))
        values[n,e,l]=z
        rows.append(dict(n=n,early=e,late=l,split=r['split'],target=r['truth'],result=z))
    for r in matched:
        for arm in ('prior','order','touch'):
            ok=all(values[v['n'],v['early'],v['late']][arm]==t for v,t in [(r['keep'],True),(r['drop'],False)])
            stats['matched/'+arm+'/'+r['split']].update(n=1,right=int(ok))
    auto=[];changes=defaultdict(lambda:dict(gain=[],loss=[]))
    for r in prev:
        n=r['n'];p=base[str(n)];v=branch[str(n)]
        market_key=f"{n}/{p['bar']}_{p['direction']}"
        z=cache.get(market_key)
        if z:assert z['input_sha']==p['entry_sha']
        b=z['facts'].get('selected_band') if z else None
        s=r['readings']['wick'];trip=s and s['both_endpoints'];ans=None
        if trip and b and p['grades']['dl']=='S':
            ans=decide(market[str(n)]['bars'],s['query'],trip['start'],r['end'],b,p['direction'])
        def hits(g):
            return [g[d]==c['reference'] and (p['bar'],p['direction'],p['entry_sha'])==
                    (c['at'],c['side'],c['input_sha']) for d,c in cells[n].items()]
        basehit=hits(v['grades']);out={}
        for arm in ('prior','order','touch'):
            gr=v['grades']
            if ans and ans[arm] is not None:
                gr=p['grades'] if ans[arm] else {d:'C' if d=='dl' else '不适用' for d in p['grades']}
            h=hits(gr);out[arm]=dict(exact=all(h),flat=sum(h),grades=gr)
            for split in (meta[n]['split'],'all'):
                key='auto/'+arm+'/'+split
                stats[key].update(n=1,exact=int(all(h)),flat=sum(h),changed=int(gr!=v['grades']))
                if all(h)!=all(basehit):changes[key]['gain' if all(h) else 'loss'].append(n)
        auto.append(dict(n=n,result=ans,arms=out,baseline_flat=sum(basehit)))
    assert sum(r['baseline_flat'] for r in auto)==340
    obj=dict(stats=stats,changes=changes,pairs=rows,auto=auto)
    path=here/'原反弹与穿越收复对照.json'
    if path.exists():assert read(path)==obj
    else:path.write_text(json.dumps(obj,ensure_ascii=False,indent=2))
    print({k:dict(v) for k,v in stats.items() if '/order/' in k})
    print({k:v for k,v in changes.items() if '/order/' in k})


if __name__=='__main__':
    run()
