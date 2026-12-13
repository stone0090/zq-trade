"""候选池固定，以冻结图上已发生的行情识别完整突破；评分在候选提名后进行。"""
from collections import Counter,defaultdict
from 核验自动DL import HERE,ROOT,STUDY,Context,digest,read,save
from 核验162例阶段目标与逐层实绩 import clock,FINAL


def events(bars,at,side,coords):
    sign=1 if side=='long' else -1
    hi,lo=('High','Low') if sign==1 else ('Low','High')
    o,h,l,c=([sign*b[key] for b in bars] for key in ('Open',hi,lo,'Close'))
    out=[]
    for i,s,*_ in coords:
        if s!=side or not max(90,at-90)<=i<at:continue
        edge=max(h[i-90:i])
        if not o[i]<=edge<c[i]:continue
        j=i+1
        while j<=at and c[j]>edge:j+=1
        if j-i<2:continue
        if j<=at:
            new_extreme=o[j]>max(h[i:j])
            out.append(dict(i=i,end=j,kind='returned',outside_open=new_extreme,edge=sign*edge))
        else:
            out.append(dict(i=i,end=at,kind='held',edge=sign*edge))
    return out


def pick(ds,old,coords):
    t,side=old;bars=ds['bars'];other='short' if side=='long' else 'long'
    at=bars[t];sign=1 if side=='long' else -1
    current=next((p for p in coords if p[:2]==list(old)),None)
    terminal=t==len(bars)-1
    contrary=sign*(at['Close']-at['Open'])<0
    opposite=events(bars,t,other,coords)
    returned=[e for e in opposite if e['kind']=='returned']
    current_inside=current is not None and sign*(at['Close']-current[2])<0
    same=events(bars,t,side,coords)
    held=[e for e in same if e['kind']=='held']
    after=bars[t+1:]
    locked=bool(after) and after[0]['High']==after[0]['Low']==at['Close']
    # Nested breakouts often have several surviving prices. The earliest one is
    # the start of the move that has still not closed back through its old edge.
    arms={}
    for name,items,eligible in [
        ('opposite',returned,terminal and contrary and current_inside),
        ('opposite_reversal',[e for e in returned if e['outside_open']],terminal and contrary and current_inside),
        ('held',held,True),('held_locked',held,locked)]:
        arms[name]=(min(e['i'] for e in items),other if 'opposite' in name else side) if eligible and items else old
    return arms,dict(opposite=returned,same=held,contrary=contrary,inside=current_inside,locked=locked)


def main():
    meta=read(HERE/'正式180例清单.json');base=read(HERE/FINAL)
    ds_all=read(STUDY.parents[1]/'GT独立判图/20261120_全库复判/读图行情.json')
    docs=read(ROOT/'当前定位覆盖与排序复核/sealed_market_choices.json')
    out={}
    for m in meta:
        k=str(m['n']);ds=ds_all[k];d=docs[k];t,s,sha=clock(base[k])
        assert digest(ds)==m['sha']==d['market_sha'] and digest(Context.freeze(ds,t,s).dataset)==sha
        arms,detail=pick(ds,(t,s),d['coords'])
        out[k]=dict(old=[t,s,sha],detail=detail,picks={name:[j,ss,digest(Context.freeze(ds,j,ss).dataset)] for name,(j,ss) in arms.items()})
    save('固定候选完整突破的四臂市场输出.json',out)
    refs={str(x['n']):x for x in read(HERE/'全180例给定入口的DL逐级核验.json')['rows']}
    grades=read(HERE/'四种父窗内历史报价的同价足长证据.json')
    stats=defaultdict(Counter);diff=defaultdict(lambda:defaultdict(list))
    for m in meta:
        k=str(m['n']);z=out[k];target=refs[k]['target']
        dl=grades[k]['given']['arms']['all/quote']==refs[k]['expected']
        before=z['old']==target and dl
        for arm,cl in z['picks'].items():
            after=cl==target and dl
            for scope in ['all',m['split']]:
                stats[arm+'/'+scope].update(n=1,correct=after,changed=cl!=z['old'],gain=after and not before,loss=before and not after)
            if cl!=z['old']:diff[arm]['changed'].append(m['n'])
            if before!=after:diff[arm]['gain' if after else 'loss'].append(m['n'])
    save('固定候选完整突破四臂严格DL得失.json',dict(counts=stats,changes=diff))
    for arm in next(iter(out.values()))['picks']:print(arm,dict(stats[arm+'/all']),dict(diff[arm]) if arm!='held' else '')
    for k in ('54','173'):print(k,out[k]['detail'],{a:v[:2] for a,v in out[k]['picks'].items()})
if __name__=='__main__':main()
