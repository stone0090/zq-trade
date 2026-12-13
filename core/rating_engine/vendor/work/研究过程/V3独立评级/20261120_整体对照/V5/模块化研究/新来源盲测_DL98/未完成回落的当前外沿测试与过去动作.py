from collections import Counter,defaultdict
from functools import lru_cache
import numpy as np
from 研究范围 import OUT, MARKET, Context, digest, scope
from 同区往返的源外技术验证 import read
from 已完成摆动归属 import path
from 检验版本封存 import save_once,sha

def quote_tests(bars,side,t,u,size):
    if t>=u:return []
    sign=1 if side=='long' else -1
    o,h,l,c=np.array([[sign*b[k] for b in bars[:u+1]] for k in ('Open','High','Low','Close')])
    h,l=np.maximum(h,l),np.minimum(h,l)
    prev=np.r_[c[0],c[:-1]];tr=np.maximum(h-l,np.maximum(np.abs(h-prev),np.abs(l-prev)))
    unit=float(np.median(tr[t-31:t+1]))
    if unit<=0 or c[t]<=o[t]:return []
    _,peaks=path(bars,side,t-1,size)
    _,observed=path(bars,side,u,size)
    current=np.median(tr[max(0,u-31):u+1])
    def real_peaks(pivs):
        ev=[]
        for i,(j,ack,direction,_) in enumerate(pivs):
            if direction!=1:continue
            left=pivs[i-1][0] if i else max(0,j-32)
            raw=left+int(np.argmax(h[left:ack+1]))
            ev.append((raw,ack,h[raw]))
        return ev
    newer=real_peaks(observed)
    results=[]
    for at,ack,edge in real_peaks(peaks):
        if not t-90<=at<ack<t or c[ack]>edge-unit or h[t]>=edge:continue
        if not 0<=edge-c[u]<=unit or np.any(c[at:u+1]>edge):continue
        touches=np.flatnonzero(h[t+1:u+1]>=edge)+(t+1)
        if not len(touches):continue
        first=int(touches[0])
        if np.min(l[ack:first+1])>edge-unit:continue
        completed=any(first<=j<=done<=u and level>=edge and level-edge<=unit for j,done,level in newer)
        # Is this test still ongoing at the final close? Full abandonment requires
        # a fresh fall from the level comparable to the scale that confirmed the preceding peak.
        outstanding=bool(np.min(c[int(touches[-1]):u+1])>=edge-size*current)
        results.append(dict(pivot=at,confirmed=ack,value=float(sign*edge),first=first,latest=int(touches[-1]),
                            completed=completed,outstanding=outstanding))
    return results

def main():
    meta=scope('development');markets=read(MARKET);refs=read(OUT/'132图新旧不同入口的辅助参考登记.json')['rows']
    pairs=read(OUT/'两个动作的行情报价各自是否对位与整链得失.json')['pair_evidence']
    secondary=defaultdict(set)
    for v in read(OUT/'同图主评与另一次动作的开发参照.json')['items']:secondary[v['n']].add(v['other'])
    gr=OUT/'冻结各候选等级的定位诊断';manifest=read(gr/'清单.json')['cases'];stats=defaultdict(Counter);rows={};changes=defaultdict(list)
    for m in meta:
        n=m['n'];k=str(n);ds=markets[k];assert digest(ds)==m['sha']
        prefix=gr/f'{n:03}.json';assert sha(prefix)==manifest[k];entries=read(prefix)['rows']
        lookup={tuple(z['point']):z for z in entries};prior=entries[0];clock=tuple(prior['point']);t,s=clock;u=len(ds['bars'])-1
        target=refs[k]['primary'];primary=tuple(target['clock'][:2]);assert lookup[primary]['sha']==target['clock'][2]
        if a:=refs[k].get('alternative'):secondary[n].add(a['clock'][0])
        bank={}
        @lru_cache(None)
        def tests(early,later,side,w):return quote_tests(ds['bars'],side,early,later,w)
        def arms(obs):
            return dict(completed=[z for z in obs if z['completed']],allow=[z for z in obs if z['completed'] or z['outstanding']],
                        open_only=[z for z in obs if not z['completed'] and z['outstanding']])
        for w in (1.5,2.,2.5):
            facts=tests(t,u,s,w) if (u,s) in lookup else [];bank[str(w)]=facts
            for name,ev in arms(facts).items():
                alt=lookup[(u,s)] if ev else prior
                for model in ('upper','fixed','combined'):
                    def right(z):return z['point']+[z['sha']]==target['clock'] and z['grades'][model]==target['grade']
                    old,new=right(prior),right(alt);arm=f'auto/{w}/{name}/{model}'
                    stats[arm].update(n=1,clock=alt['point']==list(primary),strict=new,changed=alt!=prior,gain=new and not old,loss=old and not new)
                    if old!=new:changes[arm].append(dict(n=n,source=m['cluster'],gain=new))
            for b in secondary[n]:
                if b==primary[0] or max(b,primary[0])!=u:continue
                a=min(b,primary[0]);p=tests(a,u,primary[1],w);line=pairs.get(f'{n}/{b}')
                newer_label=None if not line else line['reference'][int(b==u)]
                for name,events in arms(p).items():
                    arm=f'paired/{w}/{name}';q=stats[arm];later_primary=primary[0]==u;yes=bool(events)
                    q.update(n=1,later_primary=later_primary,vote_later=yes,correct_later=yes and later_primary,
                             displaced_earlier=yes and not later_primary,quoted=newer_label is not None)
                    if newer_label and events:
                        amount=read(OUT/f'候选与另一次动作的原行情带/{n:03}.json')['points'][f'{u}/{primary[1]}']['unit']
                        q.update(quoted_when_signalled=1,within_unit=any(newer_label[0]-amount<=z['value']<=newer_label[1]+amount for z in events))
        rows[k]=bank
    save_once(OUT/'前次已经发生与当前外沿尚待确认的实测.json',dict(stats=stats,changes=changes,rows=rows))
    print({k:dict(v) for k,v in stats.items() if '2.0/' in k and (k.endswith('/combined') or k.startswith('paired/'))})
if __name__=='__main__':main()
