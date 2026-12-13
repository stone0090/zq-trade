from collections import Counter,defaultdict
from 核验自动DL import HERE,ROOT,STUDY,Context,digest,read,save


def series(bars,at,side):
    if at<2:return None
    mul=1 if side=='long' else -1
    o,h,l,c=([mul*b[key] for b in bars[at-2:at+2]] for key in
             ('Open','High' if mul==1 else 'Low','Low' if mul==1 else 'High','Close'))
    if not (c[0]>o[0] and c[1]<o[1] and l[0]<=c[1]<=h[0] and c[2]>o[2] and c[2]>h[0]):return None
    extended=len(c)==4 and c[3]>o[3] and c[3]>max(h[:3])
    return dict(first=at-2,third=at,closes=c,first_high=h[0],next_extended=extended)


def run():
    meta={str(m['n']):m for m in read(HERE/'正式180例清单.json')}
    src=read(STUDY.parents[1]/'GT独立判图/20261120_全库复判/读图行情.json')
    docs=read(ROOT/'当前定位覆盖与排序复核/sealed_market_choices.json')
    starts=read(ROOT/'公共入口_启动首根与评估收线的独立可达性/全候选市场首根.json')
    base=read(HERE/'短窗起点离开来路后完整180例.json')
    out={}
    for k,m in meta.items():
        ds=src[k];bars=ds['bars'];b=base[k];d=docs[k];orig=starts[k]
        assert digest(ds)==m['sha']==orig['sha']==d['market_sha'] and digest(d['coords'])==orig['coords_sha']
        old=[b['bar'],b['direction'],b['entry_sha']]
        assert digest(Context.freeze(ds,*old[:2]).dataset)==old[2]
        menu=[]
        for coord,a in zip(d['coords'],orig['start'],strict=True):
            t,s=coord[:2]
            if t-a!=2:continue
            fact=series(bars,t,s)
            if fact is None:continue
            menu.append(dict(side=s,**fact))
        picks={};trigger={}
        for phase in ('three','four'):
            for which in ('first','fourth','both'):
                name=phase+'/'+which
                subset=[v for v in menu if v['side']==old[1] and (phase=='three' or v['next_extended'])
                        and ((which!='fourth' and old[0]==v['first']) or (which!='first' and old[0]==v['third']+1))]
                points={v['third'] for v in subset}
                t=next(iter(points)) if len(points)==1 else old[0]
                picks[name]=[t,old[1],digest(Context.freeze(ds,t,old[1]).dataset)]
                trigger[name]=sorted(points)
        out[k]=dict(old=old,menu=menu,picks=picks,trigger=trigger)
    save('第二根回落后第三根的完整市场提名.json',out)
    refs={str(r['n']):r for r in read(HERE/'全180例给定入口的DL逐级核验.json')['rows']}
    given=read(HERE/'给定入口扩展到各自短窗市场输出.json')
    cnt=defaultdict(Counter);diff=defaultdict(list);allpairs=defaultdict(Counter)
    for k,m in meta.items():
        z=out[k];r=refs[k];truth=r['target']
        assert given[k]['clock']==truth
        grade=given[k]['arms']['four_exact']==r['expected']
        old=z['old']==truth and grade
        assert old==(z['old']==truth and base[k]['grades']['dl']==r['expected'])
        for scope in ('all',m['split'],*(['outside'] if m['n'] not in [56,147] else [])):
            for phase in ('three','four'):
                candidates=[x for x in z['menu'] if phase=='three' or x['next_extended']]
                cells=allpairs[phase+'/'+scope];cells.update(n=1,has=bool(candidates),pairs=len(candidates))
                for role in ('first','third','fourth'):
                    cells[role]+=int(any((x['third']+1 if role=='fourth' else x[role])==truth[0] and x['side']==truth[1] for x in candidates))
            for name,cl in z['picks'].items():
                hit=cl==truth and grade
                cnt[name+'/'+scope].update(n=1,before=old,after=hit,entry=cl==truth,changed=cl!=z['old'],gain=hit and not old,loss=old and not hit)
                if scope==m['split'] and hit!=old:diff[name+'/'+scope+('/gain' if hit else '/loss')].append(m['n'])
    save('第三根独立收线的参考角色与自动得失.json',dict(counts=cnt,changes=diff,menu=allpairs))
    print({k:dict(v) for k,v in cnt.items() if k.endswith('/all')},dict(diff));print({k:dict(v) for k,v in allpairs.items() if k.endswith('/outside')})

if __name__=='__main__':run()
