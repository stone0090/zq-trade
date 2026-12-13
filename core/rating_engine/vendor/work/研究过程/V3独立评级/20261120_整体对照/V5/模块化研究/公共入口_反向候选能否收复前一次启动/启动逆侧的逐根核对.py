from pathlib import Path
from collections import defaultdict,Counter
import sys
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
sys.path.insert(0,str(ROOT/'LK同来源模板同时贴合整段与局部'))
from 同来源两种选例与冻结行情票 import read,save,study,src,digest,Context
from v3_entry_events import measure_entry

def proposal(bars,prior,other):
    at,side=prior;late,opposite=other
    assert opposite!=side
    if late<=at:return dict(reason='反方未更晚',body=False,wick=False)
    sign=1 if side=='long' else -1
    q=int(measure_entry(bars[:at+1],side)['proposal_bars']);early=at-q+1
    launch=bars[early:at+1]
    if sign*(launch[-1]['Close']-launch[0]['Open'])<=0:return dict(reason='原启动无净实体推进',early=early,body=False,wick=False)
    later_first=late+1-int(measure_entry(bars[:late+1],opposite)['proposal_bars'])
    body=min(min(sign*b['Open'],sign*b['Close']) for b in launch)
    wick=min(sign*b['Low' if sign==1 else 'High'] for b in launch)
    z=bars[late];opp_body=sign*(z['Close']-z['Open'])<0
    rec=dict(reason='已比较',early=early,later_first=later_first,late_close=z['Close'],bounds=[body*sign,wick*sign])
    for label,bound in [('body',body),('wick',wick)]:
        seen=[i for i in range(at+1,later_first) if sign*bars[i]['High' if sign==1 else 'Low']<bound]
        rec[label]=bool(seen and opp_body and sign*z['Close']<bound)
        rec[label+'_first']=seen[0] if seen else None
    return rec

def main():
    ends=read(ROOT/'公共入口_不同收线的多空动作分别竞争/纯行情方向与收线.json')
    auto=read(ROOT/'公共入口_此前两次收市仍选同一动作/候选出生复核自动182例.json')
    mkt=read(src/'读图行情.json');out={}
    for k,r in ends.items():
        ds=mkt[k];assert digest(ds)==r['source_sha']
        prior=r['prior'];other=r['finalists']['short' if prior[1]=='long' else 'long']
        z=proposal(ds['bars'],prior,other)
        rev=lambda p:[p[0],'short' if p[1]=='long' else 'long']
        mirrored=[dict(Open=-b['Open'],Close=-b['Close'],High=-b['Low'],Low=-b['High']) for b in ds['bars']]
        check=proposal(mirrored,rev(prior),rev(other));assert all(z[a]==check[a] for a in ('body','wick'))
        out[k]=dict(source_sha=r['source_sha'],prior=prior,other=other,evidence=z,
            choices={a:(other if z[a] else prior) for a in ('body','wick')})
    save(HERE/'反向动作行情选择.json',out)
    refs=defaultdict(list)
    for c in read(study/'full-visits-cells.json'):refs[str(c['n'])].append(c)
    meta={str(m['n']):m for m in read(study/'manifest.json')}
    given={str(r['n']):r for r in read(ROOT/'公共入口_80例现行评级与漏选动作/入口与六维必须分别解决的缺口.json')['rows']}
    rows=[];stats=defaultdict(Counter);changes=defaultdict(list)
    for k,r in out.items():
        p=auto[k];g=given[k];cs=refs[k];split=meta[k]['split'];truth=cs[0]['side'];n=int(k)
        assert all(c['side']==truth for c in cs)
        old=all((p['bar'],p['direction'],p['entry_sha'],p['grades'][c['dim']])==(c['at'],c['side'],c['input_sha'],c['reference']) for c in cs)
        for arm,point in r['choices'].items():
            sha=digest(Context.freeze(mkt[k],*point).dataset)
            aligned=all([*point,sha]==[c['at'],c['side'],c['input_sha']] for c in cs)
            changed=point!=r['prior']
            if not changed:exact=old
            elif aligned:
                assert g['clock']==[*point,sha];exact=not g['wrong']
            else:exact=False
            for s in ['all',split,'参考/'+truth]:
                stats[s+'/'+arm].update(n=1,aligned=int(aligned),side=int(point[1]==truth),changed=int(changed),
                    exact=int(exact),gain=int(exact and not old),loss=int(old and not exact))
            if exact!=old:changes[split+'/'+arm+('/新增' if exact else '/退步')].append(n)
            rows.append(dict(n=n,arm=arm,choice=point,sha=sha,changed=changed,aligned=aligned,old=old,exact=exact))
    save(HERE/'反向收复与整例.json',dict(rows=rows,stats=stats,changes=changes))
    print(dict(stats),dict(changes))
if __name__=='__main__':main()
