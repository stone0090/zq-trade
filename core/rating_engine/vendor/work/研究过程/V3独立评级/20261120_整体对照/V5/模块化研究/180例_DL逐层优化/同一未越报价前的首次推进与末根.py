from 旧区间双侧穿越与随后跳离的候选排序 import test


def choose(bars,t,s,coords):
    sign=1 if s=='long' else -1
    hi,lo=('High','Low') if sign==1 else ('Low','High')
    o,h,l,c=([sign*b[key] for b in bars] for key in ('Open',hi,lo,'Close'))
    current=next((p for p in coords if p[:2]==[t,s]),None)
    arms={a:t for a in ('quoted','advance','terminal_high','still_below')}
    if not current or t!=len(bars)-1:return arms,[]
    quote=sign*current[2];menu=[]
    for i,side,price,*_ in coords:
        if side!=s or price!=current[2] or not max(90,t-89)<=i<t:continue
        if not o[i]<c[i]<c[t] or min(c[i+1:t+1])<c[i]:continue
        width=0
        while width<90 and h[i-1-width]<c[i]:width+=1
        menu.append(dict(i=i,width=width,record=h[t]>=max(h[i:t]),outside=max(h[i:t+1])<quote))
    for arm in arms:
        options=[p for p in menu if (arm=='quoted' or p['width']>0) and (arm not in ('terminal_high','still_below') or p['record']) and (arm!='still_below' or p['outside'])]
        if options:arms[arm]=max(options,key=lambda p:(p['width'],-p['i']))['i']
    return arms,menu

if __name__=='__main__':test('完整突破与平价接力完整180例.json','同一未越报价前持续推进与末根',choose)
