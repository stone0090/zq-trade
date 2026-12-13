from collections import Counter,defaultdict
from pathlib import Path
from types import SimpleNamespace
from functools import lru_cache
import sys
from 初排名与同次启动 import root,here,prev,read,save
sys.path.insert(0,str(prev))
from 同侧退回研究入口 import assess
from 时序与整例核对 import Context,digest,SRC,STUDY
from scripts.v3_benchmark.modular_v5.pt_market_pool import PTMarketPool
from scripts.v3_benchmark.modular_v5 import research_runtime


def run():
    market=read(SRC/'读图行情.json')
    docs=read(root/'当前定位覆盖与排序复核/sealed_market_choices.json')
    firsts=read(root/'公共入口_启动首根与评估收线的独立可达性/全候选市场首根.json')
    actual=read(prev/'同侧退回自动182例.json')
    meta=read(STUDY/'manifest.json')
    manifest={str(m['n']):m for m in meta}
    pool=read(root/'PT当前价格对象分解审计/market_pools.json')['records']
    profiles=read(STUDY/'learned-events.json')
    heads={}
    @lru_cache(None)
    def facts(n,at,side):
        key=f'{n}/{at}_{side}'
        ctx=Context.freeze(market[n],at,side)
        if key in pool:
            item=pool[key]
            assert item['context_key']==ctx.key
            return item['facts'],item['spans']
        profile=profiles[n]['profile']
        if profile not in heads:
            heads[profile]=research_runtime.load(STUDY,profile).pt
        assert manifest[n]['cluster'] not in heads[profile]['train_sources']
        obj=PTMarketPool().produce(ctx,heads[profile]['selector'])
        return obj.facts,obj.spans
    def crossing(n,at,side,start,outer):
        sign=1 if side=='long' else -1
        bars=market[n]['bars']
        return (max(sign*b['Close'] for b in bars[start:at+1])<=sign*outer and
                sign*bars[at+1]['Open']<=sign*outer<sign*bars[at+1]['Close'])
    choices={}
    for n,p in actual.items():
        at,side=p['bar'],p['direction']
        doc,first=docs[n],firsts[n]
        assert digest(market[n])==doc['market_sha']==first['sha']
        assert digest(doc['coords'])==first['coords_sha']
        assert digest(Context.freeze(market[n],at,side).dataset)==p['entry_sha']
        key=(at,side)
        index={tuple(c[:2]):i for i,c in enumerate(doc['coords'])}
        start=first['start'][index[key]]
        arms={'current':list(key),'outer':list(key)}
        note=None
        for name,delta in [('earlier',-1),('later',1)]:
            nextpt=(at+delta,side)
            available=nextpt in index
            same=available and first['start'][index[nextpt]]==start and start<=min(at,nextpt[0])
            arms[name]=list(nextpt if available else key)
            arms['same_'+name]=list(nextpt if same else key)
            if not same or delta<0:continue
            f,sp=facts(n,at,side)
            band=f.get('selected_band')
            if not band:continue
            left,end=sp['reaction_window']
            assert end<start and start==f['launch_hypothesis']
            if left>end:continue
            bars=market[n]['bars']
            sign=1 if side=='long' else -1
            bound=band[1] if sign==1 else band[0]
            cap=max(b['High'] for b in bars[left:end+1]) if sign==1 else min(b['Low'] for b in bars[left:end+1])
            cross=crossing(n,at,side,start,cap)
            move=sign*cap>sign*bound and sign*bars[at]['Close']>sign*bound and cross
            note=dict(span=[left,end],first=start,band=band,outer=cap,close=bars[at]['Close'],body_cross=cross,move=move)
            if move:arms['outer']=list(nextpt)
        choices[n]=dict(arms=arms,note=note)
    save('只读行情的六种选点.json',choices)
    old={str(v['n']):v for v in read(root/'公共入口_同来源隔离的竞争收线训练/当前67例的入口可达与参考前缀回执.json')}
    prior=read(root/'DL同价带跨九十根证据/market_facts.json')
    cells=defaultdict(list)
    for c in read(STUDY/'full-visits-cells.json'):cells[str(c['n'])].append(c)
    ref_values={}
    for n,cs in cells.items():
        grades={}
        for c in cs:
            at,side=c['at'],c['side']
            key=f'{n}/{at}_{side}'
            if key not in ref_values:
                rec=prior[key]
                ctx=Context.freeze(market[n],at,side)
                assert digest(ctx.dataset)==c['input_sha']==rec['input_sha']
                verdict=assess(ctx,SimpleNamespace(**rec))['veto']
                ref_values[key]=dict(veto=verdict,sha=c['input_sha'])
            d=c['dim']
            g=old[n]['grades_at_references'][d]
            grades[d]='C' if ref_values[key]['veto'] and d=='dl' else '不适用' if ref_values[key]['veto'] else g
            if [at,side]==choices[n]['arms']['current']:
                assert grades[d]==actual[n]['grades'][d],(n,d)
        ref_values[n]=grades
    totals=defaultdict(Counter)
    changes=defaultdict(lambda:dict(gain=[],loss=[],pos_gain=[],pos_loss=[]))
    rows=[]
    for m in meta:
        n=str(m['n']);cs=cells[n];g=ref_values[n];results={}
        def score(point):
            pos=[[c['at'],c['side']]==point for c in cs]
            hits=[False if not ok else None if g[c['dim']] is None else c['reference']==g[c['dim']] for ok,c in zip(pos,cs)]
            return dict(exact=all(h is True for h in hits),position=all(pos),flat=hits.count(True),unknown=hits.count(None))
        pts=choices[n]['arms'];cur=score(pts['current'])
        for arm,point in pts.items():
            z=score(point);results[arm]=z
            for split in (m['split'],'all'):
                k=arm+'/'+split
                totals[k].update(n=1,changed=int(point!=pts['current']),**z)
                ds=changes[k]
                for field,prefix in [('exact',''),('position','pos_')]:
                    if z[field]!=cur[field]:
                        ds[prefix+('gain' if z[field] else 'loss')].append(int(n))
        point=old[n]['target']
        rows.append(dict(n=int(n),split=m['split'],results=results,at_given=score(point) if point else None))
    assert totals['current/all']['exact']==73 and totals['current/all']['flat']==337
    assert totals['current/all']['position']==133
    save('当前支线六种收线全库预检.json',dict(stats=totals,changes=changes,rows=rows,reference_values=ref_values))
    print({k:dict(v) for k,v in totals.items() if k.endswith('/all')})
    print('outer',changes['outer/development'],changes['outer/validation'])
    print('same', [(a,changes[a+'/all']['gain'],changes[a+'/all']['loss']) for a in ('same_earlier','same_later')])
    print('given',[(r['n'],r['split']) for r in rows if r['at_given'] and r['at_given']['exact'] and not r['results']['current']['exact']])
if __name__=='__main__':run()
