from collections import Counter,defaultdict
import json
import numpy as np
from 研究范围 import H,STUDY,MARKET,OUT,scope
from 同区往返的源外技术验证 import read

def agree(bars,side,end,ev,rad):
    names=('both','from_early','between','unbroken')
    ok=dict.fromkeys(names,False)
    if not ev:return ok
    sg=1 if side=='long' else -1
    top=max(sg*p for p in ev['band'])+(rad+1)*ev['unit']
    outside=np.array([sg*b['Close']>top for b in bars[:end+1]])
    for _,a,_ in ev['early']:
        for _,b,_ in ev['late']:
            ok['both']=True
            if end-a+1<90:continue
            ok['from_early']=True
            if b-a+1<90:continue
            ok['between']=True
            if not np.any(outside[a:b]&outside[a+1:b+1]):ok['unbroken']=True
    return ok

def main():
    data=read(MARKET);old=read(H/'九十根边界反收后完整180例.json')
    events=read(OUT/'宽窗早段与窄窗共有段的实际价位往返.json')['rows']
    human=read(OUT/'同一现行原注双窗对的市场判别.json')['evidence'];auto=read(OUT/'一宽一窄两个市场起点的可达性与严格DL.json')['rows']
    refs={r['n']:r for r in read(STUDY/'full-visits-cells.json') if r['dim']=='dl'}
    stats=defaultdict(Counter);rows=defaultdict(dict);src=defaultdict(set)
    for m in scope('development'):
        n=m['n'];k=str(n);p=old[k];r=refs[n];bars=data[k]['bars'];y=r['reference']
        aligned=(p['bar'],p['direction'],p['entry_sha'])==(r['at'],r['side'],r['input_sha'])
        was=aligned and p['grades']['dl']==y
        for key,ev in events[k].items():
            view,price,radius=key.split('/');given=view=='given'
            e=human[k]['end'] if given else auto[k]['both']['auto']['end']
            s=r['side'] if given else p['direction']
            signals=agree(bars,s,e,ev,float(radius));rows[k][key]=signals
            for name,yes in signals.items():
                label=key+'/'+name;stats[label+'/'+y].update(n=1,support=yes)
                if not given:
                    out='S' if yes else p['grades']['dl'];now=aligned and out==y
                    stats[label+'/strict'].update(n=1,strict=now,gain=now and not was,loss=was and not now)
                    if now and not was:src[label].add(m['cluster'])
    (OUT/'真实同价反应覆盖九十根的诊断与自动分数.json').write_text(json.dumps(dict(counts=stats,gain_sources={k:len(v) for k,v in src.items()},rows=rows),ensure_ascii=False,indent=1))
    print({k:dict(v) for k,v in stats.items() if k.endswith('/strict')})
if __name__=='__main__':main()
