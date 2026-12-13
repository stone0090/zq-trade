"""在指定整理窗与启动之间查找相邻且均收回的双侧试价。"""
def two_rejections(bars, span, launch):
    start,end=span
    assert 0<=start<=end-2 and end<launch<=len(bars)
    ranges=[]
    for i in range(start,end-1):
        triple=bars[i:i+3]
        lo=min(r['Low'] for r in triple)
        hi=max(r['High'] for r in triple)
        ranges.append((hi-lo,-i,lo,hi))
    _,minus_i,lo,hi=min(ranges)
    core=-minus_i
    prior=0
    witnesses=[]
    for i in range(core+3,launch):
        bar=bars[i]
        above=bar['High']>hi
        below=bar['Low']<lo
        side=0
        if lo<=bar['Close']<=hi and above!=below:
            side=1 if above else -1
        if side and prior==-side:
            witnesses.append([i-1,i])
        prior=side
    return dict(core=[core,core+2],interval=[lo,hi],pairs=witnesses)

def rate_closed_prefix(bars,side,current_grade,selected_frame=None):
    """按上游真实选点的已闭合前缀评 TY，允许复用同一上下文的候选缓存。"""
    from scripts.v3_benchmark.modular_v5.ty_candidates import frame
    if current_grade!='A':
        return current_grade
    data=frame(bars,side) if selected_frame is None else selected_frame
    if data is None:
        return current_grade
    chosen=data['candidates'][data['legacy_index']]
    z=two_rejections(bars,chosen['span'],data['launch'])
    return 'B' if z['pairs'] else current_grade
