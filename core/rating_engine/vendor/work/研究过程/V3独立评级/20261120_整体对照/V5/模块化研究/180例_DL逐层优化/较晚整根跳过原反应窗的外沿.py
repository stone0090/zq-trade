from collections import Counter,defaultdict
from 核验自动DL import HERE,ROOT,STUDY,Context,digest,read,save

def crossing(bars,early,late,side,cap):
    sign=1 if side=='long' else -1
    outer='High' if sign==1 else 'Low';inner='Low' if sign==1 else 'High';h=sign*cap
    before=all(sign*b['Close']<=h for b in bars[early:late])
    b=bars[late];opened=before and sign*b['Open']>h and sign*(b['Close']-b['Open'])>0
    gap=opened and sign*bars[late-1][outer]<=h<sign*b[inner]
    return dict(opened=opened,gap=gap)

def run():
    root=ROOT/'公共入口_内沿与外侧旧高的两道障碍'
    facts={str(r['n']):r for r in read(root/'十三个改选的外高核查.json')}
    points=read(root/'仅行情收线和方向.json')
    docs=read(ROOT/'当前定位覆盖与排序复核/sealed_market_choices.json')
    src=read(STUDY.parents[1]/'GT独立判图/20261120_全库复判/读图行情.json');meta=read(HERE/'正式180例清单.json')
    base=read(HERE/'反向前早动作确认的完整180例.json');out={}
    for m in meta:
        k=str(m['n']);p=base[k];ds=src[k];bars=ds['bars'];d=docs[k];z=points[k];old=[p['bar'],p['direction'],p['entry_sha']]
        assert digest(ds)==m['sha']==d['market_sha']==z['sha'] and digest(Context.freeze(ds,*old[:2]).dataset)==old[2]
        arms={'opened':old,'gap':old};pairs=[];f=facts.get(k)
        if f:
            e,l=f['early'],f['late'];side=z['points']['base'][1];sign=1 if side=='long' else -1;cap=f['cap']
            assert z['points']['continuous']==[e,side] and z['points']['base']==d['selected']==[l,side]
            if f['independent']:
                a,b=f['span'];hfield='High' if sign==1 else 'Low'
                assert b<e and cap==sign*max(sign*x[hfield] for x in bars[a:b+1])
                for j in d['order'][:6]:
                    t,s=d['coords'][j][:2]
                    if s!=side or t<=e:continue
                    cs=crossing(bars,e,t,s,cap);pairs.append(dict(early=e,late=t,side=s,original=t==l,**cs))
                    if t==l and old[:2]==[e,side]:
                        for arm in arms:
                            if cs[arm]:arms[arm]=[l,s,digest(Context.freeze(ds,l,s).dataset)]
        out[k]=dict(old=old,picks=arms,pairs=pairs,old_window=f)
    save('同向改选原外沿的跳空市场输出.json',out)
    refs={str(r['n']):r for r in read(HERE/'全180例给定入口的DL逐级核验.json')['rows']}
    given=read(HERE/'早试价另一端是否守住的冻结市场输出.json')['given'];stats=defaultdict(Counter);changes=defaultdict(list);scope=defaultdict(list)
    for m in meta:
        k=str(m['n']);z=out[k];r=refs[k];valid=given[k]['grades']['close']==r['expected'];old=z['old']==r['target'] and valid
        for arm,pt in z['picks'].items():
            hit=pt==r['target'] and valid
            for g in ('all',m['split']):
                stats[arm+'/'+g].update(n=1,entry=pt==r['target'],dl=hit,prior=old,changed=pt!=z['old'])
            if old!=hit:changes[arm+'/'+m['split']+('/新增' if hit else '/退步')].append(m['n'])
            for pair in z['pairs']:
                if pair[arm]:
                    role='early' if [pair['early'],pair['side']]==r['target'][:2] else 'late' if [pair['late'],pair['side']]==r['target'][:2] else 'neither'
                    scope[arm+'/'+m['split']+'/'+role].append([m['n'],pair['early'],pair['late']])
    save('同向改选跳过原外沿的严格DL得失.json',dict(counts=stats,changes=changes,scope=scope))
    print({k:dict(v) for k,v in stats.items() if k.endswith('/all')});print(dict(changes));print({k:v for k,v in scope.items() if k.startswith('gap')})
if __name__=='__main__':run()
