from collections import defaultdict,Counter
from pathlib import Path
from hashlib import sha256
import joblib
from 方向确认研究入口 import predict
from 同段次根选择与逐例计分 import here,root,prev,read,save,SRC,STUDY,Context,digest
from 触价保护支线独立核验 import load,CUR

def run():
    market=read(SRC/'读图行情.json')
    manifest=read(STUDY/'manifest.json')
    base=read(prev/'同侧退回自动182例.json')
    audit=read(here/'同根双向与收盘越界全库预检.json')
    ref=read(here/'当前支线六种收线全库预检.json')['reference_values']
    archive=read(root/'当前定位覆盖与排序复核/sealed_market_choices.json')
    weights=read(CUR/'源外系数与完整开发系数.json')['held_source']
    training=read(CUR/'来源隔离旧反应归属与整例.json')['models']
    profiles=read(STUDY/'learned-events.json')
    cohort={v['n']:v['cluster'] for v in manifest}
    withheld={v['cluster'] for v in manifest if v['split']=='validation'}
    stats=defaultdict(Counter);groups=defaultdict(Counter);dimensions=defaultdict(Counter)
    changes=defaultdict(lambda:dict(gain=[],loss=[],group_gain=[],group_loss=[]))
    control=read(Path(read(root/'active_research_control.json')['predictions']))
    result={};fresh=[];paths=[]
    cells=defaultdict(list)
    for c in read(STUDY/'full-visits-cells.json'):cells[str(c['n'])].append(c)
    for m in manifest:
        n=str(m['n']);b=base[n];t=audit['rows'][n];ds=market[n]
        assert digest(ds)==m['sha']==t['sha']
        point=t['proposals']['confirmed']
        if point==[b['bar'],b['direction']]:
            current=b
        else:
            path=here/f'新增方向依赖_{n}.json'
            if not path.exists():
                profile=profiles[n]['profile']
                sm=joblib.load(root/'入口显式候选方向'/f'{profile}.joblib')
                assert m['cluster'] not in sm['train_clusters'] and not withheld.intersection(sm['train_clusters'])
                assert all(cohort[k]!=m['cluster'] and cohort[k] not in withheld for k in training[m['cluster']]['train_cases'])
                raw=read(root/f"入口启动前原父窗长度/market_facts/{m['n']:03}.json");doc=archive[n]
                assert raw['market_sha']==doc['market_sha']==m['sha'] and doc['coords']==raw['coords']
                cached=dict(sha=m['sha'],coords=raw['coords'],original16=raw['original16'],order=doc['order'])
                out=predict(dict(dataset=ds,sha256=m['sha']),load(STUDY,profile),weights[m['cluster']],sm['model'],cached=cached)
                save(path.name,out)
            out=read(path)
            assert [out['bar'],out['direction']]==point and out['source_sha']==m['sha']
            tr=out['outer_clock']['direction_confirmation']
            assert tr['before']==[b['bar'],b['direction']] and tr['confirmed_at']==t['confirmed_at'] and tr['after']==point
            assert tr['model']==t['proposals']['model']
            for side,prob in t['scores'].items():assert abs(prob-tr['probabilities'][side])<1e-12
            current=dict(bar=out['bar'],direction=out['direction'],entry_sha=out['entry_sha'],grades=out['grades'],
                         group=out['research_horizon'],research_variant=out['research_variant'])
            paths.append(path);fresh.append(int(n))
        result[n]=current
        def hits(p):
            return {c['dim']: (p['bar'],p['direction'],p['entry_sha'],p['grades'][c['dim']])==
                              (c['at'],c['side'],c['input_sha'],c['reference']) for c in cells[n]}
        assert current['entry_sha']==digest(Context.freeze(ds,*point).dataset)
        h=hits(current);g=current['group']==m['group']
        for scope in ('all',m['split']):
            stats[scope].update(n=1,cells=len(h),exact=int(all(h.values())),flat=sum(h.values()),group=int(g))
            for key,old in [('73',b),('62',control[n])]:
                d=changes[key+'/'+scope]
                if all(h.values())!=all(hits(old).values()):d['gain' if all(h.values()) else 'loss'].append(int(n))
                if g!=(old['group']==m['group']):d['group_gain' if g else 'group_loss'].append(int(n))
        for k,v in h.items():dimensions[k].update(n=1,correct=int(v))
        groups[m['group']].update(n=1,correct=int(g))
        for c in cells[n]:
            if [c['at'],c['side']]==point:assert ref[n][c['dim']]==current['grades'][c['dim']]
    for s,st in stats.items():
        assert all(st[k]==audit['stats']['confirmed/'+s][k] for k in ('n','flat','exact'))
    save('方向确认自动182例.json',result)
    paths += [here/'方向确认自动182例.json',here/'方向确认研究入口.py',here/'同根方向及越界确认.py',prev/'同侧退回自动182例.json',STUDY/'full-visits-cells.json',root/'plan.json']
    save('方向确认整例与分组核验.json',dict(stats=stats,groups=groups,dimensions=dimensions,changes=changes,fresh=fresh,reused=182-len(fresh),
                            unscored=182*6-stats['all']['cells'],hashes={str(f):sha256(f.read_bytes()).hexdigest() for f in paths}))
    print(dict(stats),dict(changes),dict(groups))
if __name__=='__main__':run()
