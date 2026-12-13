from collections import Counter,defaultdict
from 核验自动DL import HERE,ROOT,STUDY,Context,digest,read,save
from 累计推进父窗确认的真实下游 import score


def origin_hold(bars,band,side,contact,q):
    sign=1 if side=='long' else -1
    upper='High' if sign==1 else 'Low'; lower='Low' if sign==1 else 'High'
    near=band[0] if sign==1 else -band[1]
    a=contact['start']-1
    while a>=q-89 and sign*bars[a][upper]<near:a-=1
    if a<q-89 or a+1>=contact['start']:return None
    ids=range(a+1,contact['start']);floor=min(sign*bars[i][lower] for i in ids)
    floor_index=next(i for i in ids if sign*bars[i][lower]==floor)
    excursion=range(contact['confirmed'],q+1)
    fail_close=next((i for i in excursion if sign*bars[i]['Close']<floor),None)
    fail_wick=next((i for i in excursion if sign*bars[i][lower]<floor),None)
    return dict(first=a+1,last=contact['start']-1,floor=sign*floor,floor_index=floor_index,close=fail_close,wick=fail_wick)


def run():
    raw=read(HERE/'第九十根以前试价的独立市场判断.json')
    meta={str(r['n']):r for r in read(HERE/'正式180例清单.json')}
    bands=read(ROOT/'DL同价带跨九十根证据/market_facts.json')
    market=read(STUDY.parents[1]/'GT独立判图/20261120_全库复判/读图行情.json')
    refs={str(r['n']):r for r in read(HERE/'全180例给定入口的DL逐级核验.json')['rows']}
    result={}
    for mode,rows in raw.items():
        result[mode]={}
        for k,z in rows.items():
            cl=z['clock'];at,s,sha=cl;ctx=Context.freeze(market[k],at,s)
            assert digest(ctx.dataset)==sha and digest(market[k])==meta[k]['sha']
            g=z['prior'];grades=dict.fromkeys(('close','wick'),g);obs=[]
            if z['grades']['unbroken']!=g:
                band=bands[f'{k}/{at}_{s}'];assert band['input_sha']==sha
                prices=band['facts']['selected_band'];bars=ctx.dataset['bars']
                mirror=[dict(Low=-2*b['High'],High=-2*b['Low'],Close=-2*b['Close']) for b in bars]
                for left in z['evidence']['unbroken']:
                    q=z['evidence']['q'];assert left['last']<q and left['confirmed']<=q
                    hit=origin_hold(bars,prices,s,left,q)
                    reflected=origin_hold(mirror,[-2*prices[1],-2*prices[0]],'short' if s=='long' else 'long',left,q)
                    if hit is None:assert reflected is None
                    else:
                        assert {**hit,'floor':-2*hit['floor']}==reflected
                        for arm in grades:
                            if hit[arm] is None:grades[arm]='S'
                    obs.append(dict(left=left['start'],q=q,origin=hit))
            result[mode][k]=dict(clock=cl,prior=g,grades=grades,tests=obs)
    save('早试价另一端是否守住的冻结市场输出.json',result)
    stats=defaultdict(Counter);changes=defaultdict(list)
    for mode,rows in result.items():
        for k,z in rows.items():
            m=meta[k];r=refs[k];aligned=z['clock']==r['target'];old=aligned and z['prior']==r['expected']
            for arm,g in z['grades'].items():
                hit=aligned and g==r['expected']
                for split in ('all',m['split'],*(['outside/'+m['split']] if m['n'] not in (30,71,168) else [])):
                    stats[f'{mode}/{arm}/{split}'].update(n=1,prior=old,dl=hit,changed=g!=z['prior'])
                if hit!=old:changes[f'{mode}/{arm}/'+m['split']+('/新增' if hit else '/退步')].append(m['n'])
    save('早试价守住来路的严格DL逐例得失.json',dict(stats=stats,changes=changes))
    print({k:dict(v) for k,v in stats.items() if k.endswith('/all')});print(dict(changes))
    base=read(HERE/'末根未过九十根外沿的完整180例.json');released=read(HERE/'较早同侧试价_unbroken_完整180例.json')
    cells=defaultdict(dict)
    for c in read(STUDY/'full-visits-cells.json'):cells[c['n']][c['dim']]=c
    out={};traces={}
    for k,z in result['auto'].items():
        p=(base if z['prior']==z['grades']['close'] else released)[k]
        assert [p['bar'],p['direction'],p['entry_sha']]==z['clock'] and p['grades']['dl']==z['grades']['close']
        out[k]=p
        if p!=base[k]:traces[k]=z
    bef,_,a=score(list(meta.values()),base,cells);aft,groups,b=score(list(meta.values()),out,cells)
    diff={f:[dict(n=n,delta=b[n][f]-v[f]) for n,v in a.items() if b[n][f]!=v[f]] for f in ('dl','whole','flat','group')}
    save('早试价守住来路的完整180例.json',out)
    save('早试价守住来路的全链得失与回执.json',dict(before=bef,after=aft,groups=groups,changes=diff,reused=traces))
    print({k:dict(v) for k,v in aft.items()});print(diff)
if __name__=='__main__':run()
