from collections import Counter,defaultdict
from functools import lru_cache
from pathlib import Path
import json,sys
from 逐次确认 import visits,classify

here=Path(__file__).resolve().parent
root=here.parent
old=root/'DL旧箱以外的往返和重建'
sys.path.insert(0,str(root/'公共入口_早次穿出后返回旧价带'))
from 回踩事件 import read,STUDY,SRC
from scripts.v3_benchmark.modular_v5.contracts import Context,digest


def main():
    market=read(SRC/'读图行情.json')
    meta={m['n']:m for m in read(STUDY/'manifest.json')}
    cells=defaultdict(dict)
    for c in read(STUDY/'full-visits-cells.json'):
        cells[c['n']][c['dim']]=c
    base=read(root/'公共入口_早次穿出后返回旧价带/实际自动全库.json')
    branch=read(old/'触价保护隔离支线182例.json')
    cache=read(root/'DL同价带跨九十根证据/market_facts.json')
    stages=read(old/'原注价层与自动否决.json')
    supports=read(old/'目标价带保护的实际得失.json')['rows']
    inherited=[r for r in supports if r['role']=='pairs']
    given=read(root/'DL同侧回试之间是否离开当前箱体/两侧与指定对象的对照.json')['rows']
    @lru_cache(None)
    def observe(n,lo,hi,end,side,mode):
        return visits(market[str(n)]['bars'],[lo,hi],end,side,mode)
    def price(n,at,side,sha):
        key=f'{n}/{at}_{side}'
        z=cache.get(key)
        if z:
            assert z['input_sha']==sha
            return z['facts'].get('selected_band')
        return None
    stats=defaultdict(Counter)
    rows=[]
    for r,h,g in zip(stages['pairs'],inherited,given,strict=True):
        n=r['n'];e,l,end=r['early'],r['late'],r['end'];c=cells[n]['dl']
        assert (e,l,n)==(g['early'],g['late'],g['n']) and h['n']==n
        assert digest(Context.freeze(market[str(n)],c['at'],c['side']).dataset)==h['sha']==c['input_sha']
        band=price(n,c['at'],c['side'],h['sha'])
        paired=h['support'].get('left_touch') and h['support'].get('right_touch')
        obj=dict(n=n,early=e,late=l,end=end,split=meta[n]['split'],truth=r['keep'],paired=bool(paired),
                 note=read(SRC/f'{n:03}_逐维精读.json')['dl_note'],arms={})
        for name,b in [('machine',band),('given',g['registered'])]:
            for mode in ('wick','body'):
                events=observe(n,*b,end,c['side'],mode) if b else []
                arms={}
                for rule in ('touch','test'):
                    f=classify(events,e,l-1,l,rule=='test') if b else None
                    arms[rule]=f
                    for split in ('all',meta[n]['split']):
                        key='/'.join((name,mode,rule,split,'keep' if r['keep'] else 'drop'))
                        stats[key].update(n=1,right=int(f is not None and f['keep']==r['keep']),missing=int(not b))
                obj['arms'][name+'/'+mode]=dict(band=b,events=events,readout=arms)
        rows.append(obj)
    auto=[];changes=defaultdict(lambda:dict(gain=[],loss=[]))
    for r in stages['auto']:
        n=r['n'];end=r['end'];q=end-89;trip=r['readings']['wick']['both_endpoints'] if r['readings']['wick'] else None
        b=price(n,r['at'],r['side'],r['entry_sha'])
        a=base[str(n)];v=branch[str(n)]
        assert (a['bar'],a['direction'],a['entry_sha'])==(v['bar'],v['direction'],v['entry_sha'])
        def hits(grades):
            return {d:(r['at'],r['side'],r['entry_sha'],grades[d])==(c['at'],c['side'],c['input_sha'],c['reference'])
                    for d,c in cells[n].items()}
        prior=hits(v['grades']);arms={}
        for mode in ('wick','body'):
            for rule in ('touch','test'):
                f=None;grades=v['grades']
                if trip and b and a['grades']['dl']=='S':
                    events=observe(n,*b,end,r['side'],mode)
                    f=classify(events,q,trip['start']-1,trip['points'][-1]+1,rule=='test')
                    grades=a['grades'] if f['keep'] else {d:'C' if d=='dl' else '不适用' for d in a['grades']}
                h=hits(grades);arm=mode+'/'+rule
                arms[arm]=dict(facts=f,exact=all(h.values()),flat=sum(h.values()),grades=grades)
                for split in ('all',meta[n]['split']):
                    key='auto/'+arm+'/'+split
                    stats[key].update(n=1,exact=int(all(h.values())),flat=sum(h.values()),changed=int(grades!=v['grades']))
                    if all(h.values())!=all(prior.values()):
                        changes[key]['gain' if all(h.values()) else 'loss'].append(n)
        auto.append(dict(n=n,baseline_exact=all(prior.values()),baseline_flat=sum(prior.values()),arms=arms))
    assert sum(r['baseline_exact'] for r in auto)==70 and sum(r['baseline_flat'] for r in auto)==340
    out=dict(stats=stats,changes=changes,pairs=rows,auto=auto)
    dest=here/'触价来向逐对与自动结果.json'
    if dest.exists():
        assert read(dest)==out
    else:
        dest.write_text(json.dumps(out,ensure_ascii=False,indent=2))
    print({k:dict(v) for k,v in stats.items() if (k.startswith('auto/') and k.endswith('/all'))
           or k.startswith('machine/wick/test/')})
    print(dict(changes))

if __name__=='__main__':
    main()
