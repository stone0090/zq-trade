from collections import Counter,defaultdict
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
ACTION=ROOT/'公共入口_回踩再创新高与未触发后反向跳离'
DL=ROOT/'DL所有足长窗与实际第九十根分开核验'
sys.path.insert(0,str(ACTION))
from 两个动作的市场角色 import read,seal,Context,digest,STUDY,SRC,oriented
sys.path.insert(0,str(Path.cwd()/'scripts/v3_benchmark'))
from v3_entry_events import measure_entry

def assess(data, p, span, end):
    if span is None:return dict(ready=False,reason='机器未取得准备窗')
    start=max(0,span[0]); end=min(span[1],end)
    t=p['bar'];assert end<t
    bars=oriented(data['bars'],p['direction'])
    hist=bars[start:end+1]
    if not hist or t==len(bars)-1:
        return dict(ready=False,reason='缺历史对照')
    lo=min(b[2] for b in hist);hi=max(b[3] for b in hist)
    if hi<=lo:return dict(ready=False,reason='准备区间无宽度')
    broken=[i for i in range(t+1,len(bars)) if bars[i][1]<lo]
    quote=bars[-1][1];position=(quote-lo)/(hi-lo)
    g=p['grades'];ready=g['dl']=='S' and all(g[d] in ('S','A','B') for d in ('pt','lk')) and g['sf'] in ('1st','2nd')
    recovery=next((i for i in range(broken[-1]+1,len(bars)) if bars[i][1]>=lo),None) if broken else None
    return dict(ready=ready,window=[start,end],low=lo,high=hi,first_break=broken[0] if broken else None,
                last_break=broken[-1] if broken else None,recovery=recovery,terminal=quote,position=position,
                middle=bool(ready and broken and .25<=position<=.75),inside=bool(ready and broken and 0<position<1))

def main():
    current=read(ACTION/'末根触价隔离自动182例.json')
    markets=read(SRC/'读图行情.json')
    ws={r['n']:r for r in read(DL/'182份同钟判读.json')}
    alternate=read(ROOT/'DL直接启动量与旧评级依赖/context_measurements.json')
    result={};choices={k:{} for k in ('middle','inside')}
    for k,p in current.items():
        n=int(k);z=ws[n];ds=markets[k];t=p['bar'];side=p['direction'];ctx=Context.freeze(ds,t,side)
        assert digest(ds)==z['source_sha'] and digest(ctx.dataset)==p['entry_sha']
        clock=[t,side,p['entry_sha']]
        end=t-int(measure_entry(ctx.dataset['bars'],side)['proposal_bars'])
        if z['clock']==clock:
            w=z['window'];assert w['end']==end
            span=w['spans']['selected_structure']
        else:
            cached=alternate[f'{n}/{t}_{side}'];assert cached['input_sha']==clock[2]
            span=cached['roles']['spans']['selected_structure']
        r=assess(ds,p,span,end);result[k]=dict(clock=clock,source_sha=z['source_sha'],span=span,**r)
        for method,v in choices.items():
            v[k]=dict(p,group='近2周有机会') if r.get(method) else p.copy()
    seal(HERE/'182例冻结末根的失守与返回.json',result)
    meta={str(m['n']):m for m in read(STUDY/'manifest.json')}
    stats=defaultdict(Counter);changes=[]
    for method,v in choices.items():
        for k,p in v.items():
            m=meta[k];old=current[k];assert {a:b for a,b in old.items() if a!='group'}=={a:b for a,b in p.items() if a!='group'}
            orig=old['group']==m['group'];ok=p['group']==m['group']
            for split in ('all',m['split'],m['group']):
                stats[f'{method}/{split}'].update(n=1,trigger=bool(result[k].get(method)),changed=p['group']!=old['group'],
                                                  ok=ok,old=orig,gain=ok and not orig,loss=orig and not ok)
            if result[k].get(method):changes.append(dict(n=int(k),arm=method,old=old['group'],new=p['group'],truth=m['group']))
    seal(HERE/'分组两臂逐例对照.json',dict(stats=stats,triggered=changes))
    print({s:dict(v) for s,v in stats.items() if s.endswith(('development','all','validation'))})
    print(changes)
    for arm in choices:
        if arm!='middle':continue
        check=lambda split:stats[arm+'/'+split]['ok']-stats[arm+'/'+split]['old']
        if check('all')>0 and min(check('development'),check('validation'))>=0 and sum(check(m) for m in set(x['group'] for x in meta.values()) if m!='近两周没机会')>=0:
            seal(HERE/'末根反向失守回收自动182例.json',choices[arm])
    print('165',result['165'])
if __name__=='__main__':main()
