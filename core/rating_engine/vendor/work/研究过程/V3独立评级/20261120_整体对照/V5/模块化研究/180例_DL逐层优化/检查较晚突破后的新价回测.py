from collections import Counter, defaultdict
from 核验自动DL import Context, HERE, ROOT, STUDY, digest, read, save
from 验证两次突破之间的新层根数 import earlier_break


DESIGN={106,111,170,172,173}


def inspect_pair(bars,side,early,late):
    assert early<late
    s=1 if side=='long' else -1
    h,l=('High','Low') if s==1 else ('Low','High')
    edge=max(s*b[h] for b in bars[early:late])
    future=bars[late+1:]
    closed=next((j for j,b in enumerate(future,late+1) if s*b['Close']<=edge),None)
    touch=next((j for j,b in enumerate(future,late+1) if s*b[l]<=edge),None)
    pick=early if closed is not None else late if future and touch is None else None
    return dict(early=early,late=late,late_edge=float(s*edge),first_reclose=closed,first_touch=touch,pick=pick)


def choose(base,votes,first,rank):
    votes=set(v for v in votes if v is not None)
    if not votes or base in votes or len({first[v] for v in votes})!=1:return base
    return min(votes,key=rank.get)


def main():
    raw=read(STUDY.parents[1]/'GT独立判图/20261120_全库复判/读图行情.json')
    meta=read(HERE/'正式180例清单.json');base=read(HERE/'跨日无实体候选完整180例.json')
    docs=read(ROOT/'当前定位覆盖与排序复核/sealed_market_choices.json')
    starts=read(ROOT/'公共入口_启动首根与评估收线的独立可达性/全候选市场首根.json')
    prev=read(HERE/'两次独立突破和新层年龄的市场选择.json')
    out={}
    for m in meta:
        n=m['n'];k=str(n);p=base[k];t=p['bar'];side=p['direction'];ds=raw[k];d=docs[k];o=starts[k]
        assert digest(ds)==m['sha']==d['market_sha']==o['sha'] and digest(d['coords'])==o['coords_sha']
        coords=[tuple(c[:2]) for c in d['coords']]
        first={pt:o['start'][i] for i,(pt,s) in enumerate(coords) if s==side}
        rank={coords[i][0]:j for j,i in enumerate(d['order']) if coords[i][1]==side}
        pairs=[]
        for late in sorted(first):
            for z in earlier_break(ds['bars'],side,coords,o['start'],late):
                if z['new_layer_max_bars']<90:
                    pairs.append(inspect_pair(ds['bars'],side,z['early'],late))
        i=prev[k]['picks']['young'][0];back=t
        if i!=t:
            match=[v for v in pairs if (v['early'],v['late'])==(i,t)]
            assert len(match)==1
            if match[0]['pick']==i:back=i
        involving=[v for v in pairs if t in (v['early'],v['late'])]
        options=dict(back=back,all_early=choose(t,[v['early'] for v in involving],first,rank),
                     both=choose(t,[v['pick'] for v in involving],first,rank))
        picks={a:[j,side,digest(Context.freeze(ds,j,side).dataset)] for a,j in options.items()}
        assert [t,side,p['entry_sha']]==prev[k]['base'] and digest(Context.freeze(ds,t,side).dataset)==p['entry_sha']
        out[k]=dict(base=prev[k]['base'],picks=picks,pairs=pairs)
    save('晚次突破回测的全部行情配对.json',out)
    refs={r['n']:r for r in read(HERE/'全180例给定入口的DL逐级核验.json')['rows']}
    counts=defaultdict(Counter);changes=defaultdict(list);roles={}
    for m in meta:
        n=m['n'];k=str(n);z=out[k];r=refs[n];t,side,sha=r['target'];old=z['base']==r['target'] and r['grade_hit']
        correct_side=z['base'][1]==side
        eligible=[v for v in z['pairs'] if correct_side and t in (v['early'],v['late'])]
        role={}
        for label in ('early','late'):
            ps=[v for v in eligible if v[label]==t]
            if ps:role[label]=dict(pairs=len(ps),correct=sum(v['pick']==t for v in ps),
                                   wrong=sum(v['pick'] not in (None,t) for v in ps))
        roles[k]=role
        for arm,pt in z['picks'].items():
            aligned=pt==r['target'];hit=aligned and r['grade_hit']
            for split in ('all',m['split'],*(['未用于本轮设计/'+m['split']] if n not in DESIGN else [])):
                counts[arm+'/'+split].update(n=1,entry=aligned,old=old,dl=hit,changed=pt!=z['base'],with_pair=bool(z['pairs']))
            if old!=hit:changes[arm+'/'+m['split']+('/新增' if hit else '/退步')].append(n)
    save('新价回测分辨早晚动作的逐例得失.json',dict(counts=counts,changes=changes,roles=roles,design=sorted(DESIGN)))
    print({k:dict(v) for k,v in counts.items() if '未用于' not in k});print(dict(changes))
    print('role',[(k,v) for k,v in roles.items() if v])


if __name__=='__main__':main()
