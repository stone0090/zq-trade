from 市场选点前半段 import ROOT,Context,measure_entry,sys
from 按持续位移定位冻结历史动作 import detect
from 推进确认收线与既有父窗外沿 import crossed
from 验证首次启动的三根判定收线 import deadline
from 后续反向前核早动作的顺向收线 import confirm
from 较晚整根跳过原反应窗的外沿 import crossing
from DL阶段162例的行情入口 import select as choose162
from 固定候选至95阶段的入口与DL import choose as choose171
sys.path.insert(0,str(ROOT/'公共入口_内沿与外侧旧高的两道障碍'))
from outer_clock import choose as earlier_object


def measured(ds,menu,first,mid,early,span_for,selector,model):
    bars=ds['bars'];coords=menu['coords'];pts=[tuple(c[:2]) for c in coords]
    starts=dict(zip(pts,first,strict=True))
    def origin(t,s):
        if (t,s) in starts:return starts[t,s]
        return t+1-int(measure_entry(bars[:t+1],s)['proposal_bars'])
    t,s=mid;sg=1 if s=='long' else -1
    high,low=('High','Low') if sg==1 else ('Low','High')
    def edge(start,finish):
        return max(sg*b[high] for b in bars[start:finish+1])
    events=detect(bars,True)
    parent=t
    for a,stop,peak,side,*_ in events:
        if (peak,side)!=(t,s) or stop<=t:continue
        span=span_for(t,s)
        if span and span[0]<=min(span[1],a-1):
            level=sg*edge(span[0],min(span[1],a-1))
            if crossed(bars,s,t,stop,level):parent=stop
    t=parent
    if any((stop,peak,side)==(t+1,t,s) for _,stop,peak,side,*_ in events):
        span=span_for(t,s);a=origin(t,s)
        if span and span[0]<=min(span[1],a-1):
            level=edge(span[0],min(span[1],a-1));bar,nxt=bars[t:t+2]
            if (sg*bars[t-1]['Close']<=level<sg*bar['Open'] and sg*bar[low]<=level<sg*bar['Close']
                and sg*nxt[low]>level and sg*nxt['Close']>max(sg*nxt['Open'],sg*bar[high])
                and bar['time'][:10]==nxt['time'][:10]):t+=1
    relay=t;last=len(bars)-1
    if t==last-1 and origin(t,s)<=t and starts.get((last,s))==origin(t,s):
        a=origin(t,s)
        if (a>=90 and all(sg*(b['Close']-b['Open'])>0 for b in bars[t:])
            and sg*(bars[last]['Close']-bars[t][high])>0
            and max(sg*b['Close'] for b in bars[a:])<=edge(a-90,a-1)):t=last
    tail=t
    if early['adjacent'][1]==s:
        pool={early['body'],early['adjacent'],*(pts[i] for i in menu['order'][:6])}
        patterns=[]
        for a in sorted({origin(*p) for p in pool if p[1]==s}):
            v=deadline(bars,a,s,'外沿')
            if v and (a<=t<=v['third'] or t==v['first']):patterns.append(v)
        if len(patterns)>1:
            a,b=patterns[0]['start'],patterns[-1]['start']
            if (len(patterns)==b-a+1 and b<=a+2 and len({(v['first'],v['price']) for v in patterns})==1
                and all(sg*bars[j]['Close']>max(sg*bars[j]['Open'],sg*bars[j-1]['Close']) for j in range(a,b+1))):
                t=patterns[0]['third']
    repeat=(t,s);prior=early['birth'];flip=early['body']
    if prior!=flip and repeat==flip and confirm(bars,prior,flip,origin(*flip))['range']:t,s=prior
    reverse=(t,s);native=tuple(menu['selected'])
    if s=='long' and native[1]==s and t<native[0]:
        _,z=earlier_object(ds,coords,menu['order'],selector)
        if z.get('early')==t and z.get('cap') is not None and z['cap']>z['band'][1] and crossing(bars,t,native[0],s,z['cap'])['gap']:
            t,s=native
    base=(t,s)
    later=choose162(ds,base,coords,first,native,not menu['gate']['apply_augmented'],model)
    end=choose171(ds,later[-1],coords)
    return dict(parent=(parent,mid[1]),relay=(relay,mid[1]),tail=(tail,mid[1]),repeat=repeat,
                reverse=reverse,base=base,point162=later[-1],point171=end[-1])
