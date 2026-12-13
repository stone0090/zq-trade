from collections import Counter, defaultdict

import numpy as np

from 核验自动DL import Context, HERE, ROOT, STUDY, digest, read, save


def earlier_break(bars, side, coords, starts, late):
    sign=1 if side=='long' else -1
    c=sign*np.array([b['Close'] for b in bars])
    hi=sign*np.array([b['High' if sign==1 else 'Low'] for b in bars])
    lo=sign*np.array([b['Low' if sign==1 else 'High'] for b in bars])
    late_start=starts[coords.index((late,side))]
    found=[]
    for i,(e,s) in enumerate(coords):
        if s!=side or e<90 or e+1>=late_start or starts[i]>e:
            continue
        edge=hi[e-90:e].max()
        if not c[e-1]<=edge<c[e]:
            continue
        between=slice(e+1,late)
        if c[between].min()<=edge or lo[e+1:late_start].max()<=edge:
            continue
        if c[late]<=hi[e:late].max():
            continue
        found.append(dict(early=e,first=starts[i],edge=float(sign*edge),new_layer_max_bars=late_start-e))
    return found


def choose(candidates, old):
    origins={v['first'] for v in candidates}
    return min(v['early'] for v in candidates) if len(origins)==1 else old


def main():
    raw=read(STUDY.parents[1]/'GT独立判图/20261120_全库复判/读图行情.json')
    meta=read(HERE/'正式180例清单.json');base=read(HERE/'跨日无实体候选完整180例.json')
    docs=read(ROOT/'当前定位覆盖与排序复核/sealed_market_choices.json')
    origins=read(ROOT/'公共入口_启动首根与评估收线的独立可达性/全候选市场首根.json')
    out={}
    for m in meta:
        n=m['n'];k=str(n);p=base[k];ds=raw[k];d=docs[k];o=origins[k];t=p['bar'];s=p['direction']
        assert digest(ds)==m['sha']==d['market_sha']==o['sha'] and digest(d['coords'])==o['coords_sha']
        assert digest(Context.freeze(ds,t,s).dataset)==p['entry_sha']
        coords=[tuple(c[:2]) for c in d['coords']]
        found=earlier_break(ds['bars'],s,coords,o['start'],t)
        picks={}
        for arm,choices in [('unbounded',found),('young',[v for v in found if v['new_layer_max_bars']<90])]:
            at=choose(choices,t)
            picks[arm]=[at,s,digest(Context.freeze(ds,at,s).dataset)]
        out[k]=dict(base=[t,s,p['entry_sha']],found=found,picks=picks)
    save('两次独立突破和新层年龄的市场选择.json',out)
    refs={r['n']:r for r in read(HERE/'全180例给定入口的DL逐级核验.json')['rows']}
    counts=defaultdict(Counter);changes=defaultdict(list)
    for m in meta:
        n=m['n'];k=str(n);z=out[k];r=refs[n];old=z['base']==r['target'] and r['grade_hit']
        for arm,pt in z['picks'].items():
            aligned=pt==r['target'];hit=aligned and r['grade_hit']
            for split in ('all',m['split'],*(['development_without_design'] if m['split']=='development' and n not in (170,172) else [])):
                counts[arm+'/'+split].update(n=1,old=old,changed=pt!=z['base'],entry=aligned,dl=hit)
            if old!=hit:changes[arm+'/'+m['split']+('/新增' if hit else '/退步')].append(n)
    assert counts['young/all']['old']==133
    save('两次突破和短平台的逐例增退.json',dict(counts=counts,changes=changes))
    print({k:dict(v) for k,v in counts.items()});print(dict(changes))
    for k in ('170','172'):print(k,out[k])


if __name__=='__main__':main()
