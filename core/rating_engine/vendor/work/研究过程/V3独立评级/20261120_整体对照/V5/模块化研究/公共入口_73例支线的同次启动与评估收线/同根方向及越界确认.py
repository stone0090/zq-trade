from collections import Counter,defaultdict
from pathlib import Path
import sys,importlib.util
from 初排名与同次启动 import here,root,prev,read,save
from 同段次根选择与逐例计分 import SRC,STUDY,Context,digest

def load_module(path):
    spec=importlib.util.spec_from_file_location('frozen_direction',path)
    mod=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

def last_break(bars,at):
    for k in range(at,max(0,at-3),-1):
        if bars[k]['Close']>bars[k-1]['High']:
            return k,'long'
        if bars[k]['Close']<bars[k-1]['Low']:
            return k,'short'
    return None,None

def run():
    import joblib
    archive=root/'公共入口_固定所选收线比较双向'
    old=read(archive/'仅行情收线和方向.json')
    model_module=load_module(archive/'同根方向.py')
    profiles=read(root/'公共入口_对称化方向评分/冻结选点.json')
    market=read(SRC/'读图行情.json')
    base=read(prev/'同侧退回自动182例.json')
    cells=defaultdict(list)
    for c in read(STUDY/'full-visits-cells.json'):cells[str(c['n'])].append(c)
    reference=read(here/'当前支线六种收线全库预检.json')['reference_values']
    manifest=read(STUDY/'manifest.json')
    changes=defaultdict(lambda:dict(gain=[],loss=[],position_gain=[],position_loss=[]))
    stats=defaultdict(Counter)
    rows={}
    for m in manifest:
        n=str(m['n']); b=base[n]; at=b['bar']; side=b['direction']; doc=old[n]
        assert m['sha']==doc['sha']==digest(market[n])
        pt=[at,side]
        if doc['points']['base']==pt:
            proposal=doc['points']['local']
            scores=doc['probabilities']
        else:
            raw=read(root/'入口启动前原父窗长度/market_facts'/f"{m['n']:03}.json")
            assert raw['market_sha']==m['sha']
            members={v[1] for v in raw['coords'] if v[0]==at}
            if len(members)==1:
                assert members=={side}
                scores={side:None};proposal=pt
            else:
                model=joblib.load(root/'入口显式候选方向'/f"{profiles[n]['profile']}.joblib")
                assert m['cluster'] not in model['train_clusters']
                prob,*_=model_module.sym.symmetric(model['model'],raw['original16'])
                proposal,scores=model_module.direction(raw['coords'],prob,pt)
        bars=market[n]['bars']
        j,signal=last_break(bars,at)
        # Mirror only the four relevant bars, using the original coordinate at the right edge.
        clip=bars[max(0,at-3):at+1]
        mirrored=[dict(High=-v['Low'],Low=-v['High'],Close=-v['Close']) for v in clip]
        mk,ms=last_break(mirrored,len(clip)-1)
        assert ms=={'long':'short','short':'long',None:None}[signal]
        assert (None if mk is None else mk+at-len(clip)+1)==j
        selected=proposal if signal==proposal[1] else pt
        price=[at,signal] if signal in scores else pt
        arms=dict(base=pt,model=proposal,confirmed=selected,price=price)
        def score(point):
            pos=[point==[c['at'],c['side']] for c in cells[n]]
            ok=[aligned and reference[n][c['dim']]==c['reference'] for c,aligned in zip(cells[n],pos)]
            assert all(not aligned or reference[n][c['dim']] is not None for c,aligned in zip(cells[n],pos))
            return dict(exact=all(ok),flat=sum(ok),position=all(pos))
        current=score(pt)
        for name,point in arms.items():
            z=score(point)
            scopes=['all',m['split']]
            if any(c['side']=='short' for c in cells[n]):scopes.append('short_ref')
            if len(cells[n])==6:scopes.append('six')
            for scope in scopes:
                k=name+'/'+scope
                stats[k].update(n=1,changed=int(point!=pt),**z)
                for field,prefix in [('exact',''),('position','position_')]:
                    if z[field]!=current[field]:
                        changes[k][prefix+('gain' if z[field] else 'loss')].append(int(n))
        rows[n]=dict(sha=m['sha'],entry_sha=b['entry_sha'],proposals=arms,scores=scores,signal=signal,confirmed_at=j)
    assert stats['base/all']['exact']==73 and stats['base/all']['flat']==337
    save('同根双向与收盘越界全库预检.json',dict(stats=stats,changes=changes,rows=rows))
    print({k:dict(v) for k,v in stats.items() if k.endswith('/all') or k.startswith('confirmed')})
    print({k:v for k,v in changes.items() if k.startswith('confirmed')})
if __name__=='__main__':run()
