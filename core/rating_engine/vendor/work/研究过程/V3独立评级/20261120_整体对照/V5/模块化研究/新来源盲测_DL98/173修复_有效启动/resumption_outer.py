"""Find a new defended swing break after the original launch body was fully retraced."""
from statistics import median

from swing_break_retest import break_at


def propose(bars,points,baseline):
    t,side=baseline
    end=len(bars)-1
    if t<32 or end-t<8:
        return baseline,{}
    s=1 if side=='long' else -1
    o=s*bars[t]['Open']
    old_close=s*bars[t]['Close']
    low,high=('Low','High') if s==1 else ('High','Low')
    unit=median(b['High']-b['Low'] for b in bars[t-32:t])
    if unit<=0:
        return baseline,{}
    options=[]
    for at,new_side in points:
        if new_side!=side or at<end-9 or at<t+7:
            continue
        q=break_at(bars,at,side)
        if q is None or q.pivot<=t or s*q.boundary<=old_close:
            continue
        resets=[i+1 for i in range(t+1,at-1) if s*bars[i]['Close']<o and
                s*bars[i+1]['Close']<o and min(s*bars[i]['Close'],s*bars[i+1]['Close'])<o-unit*.5]
        if not resets:
            continue
        reset=resets[-1]
        edge=s*q.boundary
        tests=[i for i in range(reset+1,at) if s*bars[i][high]>=edge and s*bars[i]['Close']<=edge]
        if len(tests)==0 or s*bars[at]['Close']<=s*bars[t][high]:
            continue
        options.append((q,reset,tests))
    if not options:
        return baseline,{}
    q,reset,tests=max(options,key=lambda x:(s*x[0].boundary,x[0].retreat,-x[0].at))
    return (q.at,q.side),{'restarted_outer':{'reset':reset,'outer':q.boundary,
                                             'first_test':q.pivot,'post_reset_tests':tests}}
