from collections import Counter,defaultdict
from hashlib import sha256
import json
from pathlib import Path
import sys
import joblib
from threadpoolctl import threadpool_limits
from 单根已越价位研究入口 import PREV, predict
from 复算受影响依赖 import read, Context,digest,SF,STUDY,ROOT,CUR,load,src,research_runtime,PriceContours,prepare_training,fit_old
HERE=Path(__file__).resolve().parent

def save(name,data):
    path=HERE/name
    if path.exists():
        assert read(path)==json.loads(json.dumps(data))
    else:
        path.write_text(json.dumps(data,ensure_ascii=False,indent=2,allow_nan=False))

def main():
    pre=read(HERE/'已越价位与两侧距离逐例.json'); rows={r['n']:r for r in pre['rows'] if r['arm']=='market'}
    baseline=read(PREV/'含中间调用核查的自动182例.json')
    base62=read(read(ROOT/'active_research_control.json')['predictions'])
    market=read(src/'读图行情.json');profiles=read(STUDY/'learned-events.json');meta=read(STUDY/'manifest.json')
    docs=read(ROOT/'当前定位覆盖与排序复核/sealed_market_choices.json')
    coef=read(CUR/'源外系数与完整开发系数.json')['held_source'];cofit=read(CUR/'来源隔离旧反应归属与整例.json')['models']
    cluster={r['n']:r['cluster'] for r in meta};validation={r['cluster'] for r in meta if r['split']=='validation'}
    cells=defaultdict(list)
    for c in read(STUDY/'full-visits-cells.json'):cells[c['n']].append(c)
    need={r['n'] for r in rows.values() if r['market'].get('signal')}
    assert len(need)==20
    def checkpoint(n):return HERE/f'动能实际调用_{n}.json'
    if any(not checkpoint(n).exists() for n in need):
        templates=prepare_training();rank=fit_old(STUDY,market)
    models={};all_rows={};stats=defaultdict(Counter);changes=defaultdict(lambda:defaultdict(list));dims=defaultdict(Counter);groups=defaultdict(Counter)
    for m in sorted(meta,key=lambda r:r['n']!=103):
        n=m['n'];k=str(n);p=baseline[k];ds=market[k];r=rows[n];f=profiles[k]['profile']
        assert digest(ds)==m['sha'] and digest(Context.freeze(ds,p['bar'],p['direction']).dataset)==p['entry_sha']==r['sha']
        if n in need:
            if not checkpoint(n).exists():
                if f not in models:
                    pt=research_runtime.load(STUDY,f).pt
                    head=PriceContours(templates[f],read(ROOT/f'LK市场父窗绑定实际价带/training_{f}.json'),pt['selector'])
                    sf=read(SF/f'最高动作分_{f}.json');side=joblib.load(ROOT/f'入口显式候选方向/{f}.joblib')
                    models[f]=(load(STUDY,f),head,sf,side,pt['train_sources'])
                bundle,head,sf,side,allowed=models[f]
                for keys in [head.allowed,sf['allowed'],side['train_clusters'],allowed,rank[f][0],{cluster[i] for i in cofit[m['cluster']]['train_cases']}]:
                    assert m['cluster'] not in keys and not validation.intersection(keys)
                tape=read(ROOT/f'入口启动前原父窗长度/market_facts/{n:03}.json');d=docs[k]
                assert tape['market_sha']==d['market_sha']==m['sha'] and tape['coords']==d['coords']
                raw=predict(dict(dataset=ds,sha256=m['sha']),bundle,coef[m['cluster']],side['model'],head,rank[f][1],sf,
                            cached=dict(sha=m['sha'],coords=d['coords'],order=d['order'],original16=tape['original16']))
                assert raw['DN已越价位核验']['fact']==r['market']
                save(checkpoint(n).name,raw)
            rec=read(checkpoint(n))
            assert rec['source_sha']==m['sha'] and rec['entry_sha']==r['sha'] and rec['DN已越价位核验']['fact']==r['market']
            out=dict(bar=rec['bar'],direction=rec['direction'],entry_sha=rec['entry_sha'],grades=rec['grades'],group=rec['research_horizon'],research_variant=rec['research_variant'])
            print(n,out['grades']['dn'],p['group'],out['group'],flush=True)
        else:out=p
        all_rows[k]=out
        assert (out['bar'],out['direction'],out['entry_sha'])==(p['bar'],p['direction'],p['entry_sha'])
        def hit(v,c):
            return (v['bar'],v['direction'],v['entry_sha'],v['grades'][c['dim']])==(c['at'],c['side'],c['input_sha'],c['reference'])
        hits=[hit(out,c) for c in cells[n]]
        for scope in ('all',m['split']):
            stats[scope].update(n=1,cells=len(hits),exact=int(all(hits)),flat=sum(hits),group=int(out['group']==m['group']))
            for v,name in [(p,'79'),(base62[k],'62')]:
                g0=v['group']==m['group'];g1=out['group']==m['group'];x0=all(hit(v,c) for c in cells[n])
                diff=changes[name+'/'+scope]
                if x0!=all(hits):diff['gain' if all(hits) else 'loss'].append(n)
                if g0!=g1:diff['group_gain' if g1 else 'group_loss'].append(n)
        for c,h in zip(cells[n],hits):dims[c['dim']].update(n=1,correct=int(h))
        groups[m['group']].update(n=1,correct=int(out['group']==m['group']))
    assert stats['all']['n']==182 and stats['all']['cells']==601
    save('已越价位自动182例.json',all_rows)
    receipts=[HERE/'已越价位自动182例.json',HERE/'单根已越价位研究入口.py',HERE/'已越报价与收盘回吐.py',PREV/'含中间调用核查的自动182例.json']+[checkpoint(n) for n in sorted(need)]
    save('真实动能与整例计分.json',dict(stats=stats,changes=changes,dimensions=dims,groups=groups,reused=182-len(need),fresh=sorted(need),unscored=491,hashes={str(p):sha256(p.read_bytes()).hexdigest() for p in receipts}))
    print(dict(stats),dict(changes))
if __name__=='__main__':
    with threadpool_limits(limits=1):
        main()
