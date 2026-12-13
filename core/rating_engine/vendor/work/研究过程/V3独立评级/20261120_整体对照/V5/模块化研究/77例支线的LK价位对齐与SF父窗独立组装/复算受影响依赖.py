from collections import Counter,defaultdict
from hashlib import sha256
import sys
import joblib
from 两个模块配对 import HERE,ROOT,LK,SF,STUDY,read,save
from 同一入口的联合研究推理 import PriceContours,predict
from 形态与数值同源正反对照 import src,prepare_training,Context,digest,research_runtime
from 方向确认真实依赖核对 import load,CUR
sys.path.insert(0,str(ROOT/'DL以已有父窗排序选同段比较点'))
from 先筛位置再取首选 import fit_old

def main():
    base=read(LK/'复核整段与局部自动182例.json')
    control=read(read(ROOT/'active_research_control.json')['predictions'])
    pre=read(HERE/'四格整例预检.json');gate=pre['stats']
    assert all(gate['both/'+s]['exact']>gate['base/'+s]['exact'] for s in ('development','validation'))
    assert not pre['changes'].get('both/all/loss') and gate['both/all']['flat']>=341
    meta=read(STUDY/'manifest.json');profiles=read(STUDY/'learned-events.json')
    market=read(src/'读图行情.json');tr=prepare_training();rank=fit_old(STUDY,market)
    preSF={r['n']:r for r in read(SF/'182例实际时点仅替换SF的对照.json')['records']}
    previous_lk=read(LK/'同模板两种距离的全库配对.json')['contexts']
    shifted=read(LK/'平移价格原点的分项与整例.json')['contexts']
    docs=read(ROOT/'当前定位覆盖与排序复核/sealed_market_choices.json')
    coef=read(CUR/'源外系数与完整开发系数.json')['held_source'];cofit=read(CUR/'来源隔离旧反应归属与整例.json')['models']
    cl={m['n']:m['cluster'] for m in meta}
    blocked={m['cluster'] for m in meta if m['split']=='validation'}
    models={};values={};stats=defaultdict(Counter);dims=defaultdict(Counter);groups=defaultdict(Counter)
    changes=defaultdict(lambda:dict(gain=[],loss=[],group_gain=[],group_loss=[]))
    cells=defaultdict(list)
    for c in read(STUDY/'full-visits-cells.json'):cells[c['n']].append(c)
    impacts={};fresh=[];rows={r['n']:r for r in pre['rows']}
    for m in meta:
        n=m['n'];key=str(n);g=base[key];r=rows[n];ds=market[key]
        assert m['sha']==digest(ds) and g['entry_sha']==digest(Context.freeze(ds,g['bar'],g['direction']).dataset)==r['sha']
        if not r['affected']:out=g
        else:
            f=profiles[key]['profile'];file=f'真实依赖_{n}.json';path=HERE/file
            if f not in models:
                pt=research_runtime.load(STUDY,f).pt
                head=PriceContours(tr[f],read(ROOT/f'LK市场父窗绑定实际价带/training_{f}.json'),pt['selector'])
                sfhead=read(SF/f'最高动作分_{f}.json')
                sh=joblib.load(ROOT/f'入口显式候选方向/{f}.joblib')
                models[f]=(load(STUDY,f),head,sfhead,sh,pt['train_sources'])
            bundle,head,sfhead,sh,pt_allowed=models[f]
            for sources in (set(head.allowed),set(sfhead['allowed']),set(pt_allowed),rank[f][0],set(sh['train_clusters']),{cl[i] for i in cofit[m['cluster']]['train_cases']}):
                assert m['cluster'] not in sources and not blocked.intersection(sources)
            if not path.exists():
                raw=read(ROOT/f'入口启动前原父窗长度/market_facts/{n:03}.json');d=docs[key]
                assert raw['market_sha']==d['market_sha']==m['sha'] and raw['coords']==d['coords']
                cached=dict(sha=m['sha'],coords=d['coords'],order=d['order'],original16=raw['original16'])
                record=predict(dict(dataset=ds,sha256=m['sha']),bundle,coef[m['cluster']],sh['model'],head,rank[f][1],sfhead,cached)
                save(file,record)
            rec=read(path)
            assert rec['source_sha']==m['sha'] and (rec['bar'],rec['direction'],rec['entry_sha'])==(g['bar'],g['direction'],g['entry_sha'])
            point=f"{n}/{g['bar']}_{g['direction']}"
            expected_arms=shifted[point].get('arms',previous_lk[point]['arms'])
            assert rec['LK_whole_contour']['arms']==expected_arms,(n,'LK arms',rec['LK_whole_contour']['arms'],expected_arms)
            s=preSF[n];sf=rec['SF_scope_evidence']
            if s['state']=='available':
                assert s['first']==sf['first'] and s['window']==sf['window'] and s['move']==sf['move'],(n,'SF',s,sf)
                if s['highest'] is not None:assert abs(sf['highest']-s['highest'])<1e-8
            out=dict(bar=rec['bar'],direction=rec['direction'],entry_sha=rec['entry_sha'],grades=rec['grades'],group=rec['research_horizon'],research_variant=rec['research_variant'])
            fresh.append(n)
            impacts[key]=dict(changed={d:[g['grades'][d],v] for d,v in out['grades'].items() if v!=g['grades'][d]},group=[g['group'],out['group']],expected=m['group'])
            print(n,impacts[key],flush=True)
        values[key]=out
        def hits(p):return {c['dim']:(p['bar'],p['direction'],p['entry_sha'],p['grades'][c['dim']])==(c['at'],c['side'],c['input_sha'],c['reference']) for c in cells[n]}
        hh=hits(out);gg=out['group']==m['group']
        for s in ('all',m['split']):
            stats[s].update(n=1,cells=len(hh),exact=int(all(hh.values())),flat=sum(hh.values()),group=int(gg))
            for label,prev in [('77',g),('62',control[key])]:
                ch=changes[label+'/'+s];old=all(hits(prev).values());oldg=prev['group']==m['group']
                if old!=all(hh.values()):ch['gain' if not old else 'loss'].append(n)
                if gg!=oldg:ch['group_gain' if gg else 'group_loss'].append(n)
        for d,res in hh.items():dims[d].update(n=1,correct=int(res))
        groups[m['group']].update(n=1,correct=int(gg))
    assert len(values)==182 and stats['all']['cells']==601
    save('联合真实自动182例.json',values)
    paths=[HERE/'联合真实自动182例.json',HERE/'同一入口的联合研究推理.py',HERE/'四格整例预检.json',LK/'复核整段与局部自动182例.json']+[HERE/f'真实依赖_{n}.json' for n in fresh]
    save('联合实测计分.json',dict(stats=stats,changes=changes,dimensions=dims,groups=groups,fresh=fresh,reused=182-len(fresh),unscored=491,impacts=impacts,
                                    hashes={str(p):sha256(p.read_bytes()).hexdigest() for p in paths}))
    print(dict(stats),dict(changes))
if __name__=='__main__':main()
