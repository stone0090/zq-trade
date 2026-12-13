from 同一未越报价前的首次推进与末根 import choose as basis
from 旧区间双侧穿越与随后跳离的候选排序 import test


def choose(bars,t,s,coords):
    arms,menu=basis(bars,t,s,coords)
    sign=1 if s=='long' else -1
    field='High' if sign==1 else 'Low'
    c=[sign*b['Close'] for b in bars];h=[sign*b[field] for b in bars]
    j=arms['still_below']
    dip=any(c[i]<c[i-1] for i in range(j+1,t))
    breaks=c[t]>max(h[j:t],default=c[t])
    return {'retreat':j if dip else t,'renew':j if dip and breaks else t},menu

if __name__=='__main__':test('完整突破与平价接力完整180例.json','同一未越报价前回试与续推',choose)
