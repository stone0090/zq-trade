from collections import Counter, defaultdict
import numpy as np
from 核验自动DL import Context, HERE, ROOT, STUDY, digest, read, save


def deadline(bars, start, side, arm):
    if start < 90 or start+3 >= len(bars):
        return None
    sign=1 if side=='long' else -1
    field='High' if sign==1 else 'Low'
    prior=[sign*b[field] for b in bars[start-90:start]]
    edge=max(prior) if arm=='外沿' else float(np.quantile(prior,.90))
    closes=[sign*b['Close'] for b in bars[start:start+6]]
    if max(closes[:3])>edge or closes[2]<=sign*bars[start]['Open']:
        return None
    first=next((start+i for i in range(3,len(closes)) if closes[i]>edge),None)
    if first is None:
        return None
    return dict(start=start,third=start+2,first=first,price=sign*edge,
                closes=[sign*c for c in closes[:first-start+1]])


def generate():
    meta=read(HERE/'正式180例清单.json')
    base=read(HERE/'相邻外沿候选完整180例.json')
    menus=read(HERE/'仅行情入口提案.json')
    markets=read(STUDY.parents[1]/'GT独立判图/20261120_全库复判/读图行情.json')
    docs=read(ROOT/'当前定位覆盖与排序复核/sealed_market_choices.json')
    starts=read(ROOT/'公共入口_启动首根与评估收线的独立可达性/全候选市场首根.json')
    out={}
    for m in meta:
        k=str(m['n']); d=docs[k]; s=starts[k]; ds=markets[k]; old=base[k]
        assert digest(ds)==m['sha']==d['market_sha']==s['sha'] and digest(d['coords'])==s['coords_sha']
        at,side=old['bar'],old['direction']
        assert digest(Context.freeze(ds,at,side).dataset)==old['entry_sha']
        by_coord={tuple(v[:2]):start for v,start in zip(d['coords'],s['start'],strict=True)}
        pool={tuple(c) for c in menus[k]['menu']} | {(at,side)}
        possible=sorted({by_coord[c] for c in pool if c[1]==side})
        result={}
        for arm in ('外沿','分位'):
            facts=[f for start in possible if (f:=deadline(ds['bars'],start,side,arm)) is not None]
            active=[f['third'] for f in facts if f['start']<=at<=f['third'] or at==f['first']]
            pick=active[0] if len(active)==1 else at
            result[arm]=dict(clock=[pick,side,digest(Context.freeze(ds,pick,side).dataset)],
                             proposals=facts,associated=active)
        out[k]=dict(base=[at,side,old['entry_sha']],arms=result)
    return out


def main():
    outputs=generate()
    save('三根未过的市场入口.json',outputs)
    rows=read(HERE/'首轮计分与逐例得失.json')['rows']
    tally=defaultdict(Counter);changes=defaultdict(list)
    for row in rows:
        n=row['n']; p=outputs[str(n)]; target=row['reference']; old=p['base']==target
        for arm,r in p['arms'].items():
            hit=r['clock']==target
            proposed=p['base'][1]==target[1] and any(f['third']==target[0] for f in r['proposals'])
            for split in ('all',row['split']):
                c=tally[arm+'/'+split]
                c.update(n=1,base=old,new=hit,changed=r['clock']!=p['base'],gains=hit and not old,
                         losses=old and not hit,new_proposed=proposed and not old)
            if old!=hit:
                changes[arm+'/'+row['split']+('/新增' if hit else '/退步')].append(n)
    save('三根未过的入口得失.json',dict(counts=tally,changes=changes))
    print(dict(tally));print(dict(changes))


if __name__=='__main__':
    main()
