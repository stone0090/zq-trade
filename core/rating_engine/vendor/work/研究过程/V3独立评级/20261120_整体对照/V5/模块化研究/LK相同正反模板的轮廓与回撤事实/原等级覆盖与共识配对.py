from collections import Counter,defaultdict
from 形态与数值同源正反对照 import root,current,here,study,read,save

def grade(base,raw,arms,restore,agree):
    if base not in ('A','B'):return base
    if restore and arms['shape']==raw and raw in ('A','B'):return raw
    return (arms['both'] or base) if agree else base

def run():
    docs=read(here/'同模板两种距离的全库配对.json')['contexts']
    ctx=read(read(root/'active_research_control.json')['context_receipts'])['records']
    meta=read(study/'manifest.json')
    base=read(current/'方向确认自动182例.json')
    refs=read(current/'当前支线六种收线全库预检.json')['reference_values']
    cells=defaultdict(list)
    for c in read(study/'full-visits-cells.json'):cells[c['n']].append(c)
    stats=defaultdict(Counter);diff=defaultdict(lambda:dict(gain=[],loss=[]));rows=[];given=[]
    models={'base':(False,False),'restore':(True,False),'consensus':(False,True),'both':(True,True)}
    for m in meta:
        n=m['n'];s=m['split'];p=base[str(n)];cs=cells[n]
        for mode in ('auto','given'):
            lk=next((c for c in cs if c['dim']=='lk'),None)
            if mode=='given' and not lk:continue
            at,side,sha,b=(p['bar'],p['direction'],p['entry_sha'],p['grades']['lk']) if mode=='auto' else (lk['at'],lk['side'],lk['input_sha'],refs[str(n)]['lk'])
            k=f'{n}/{at}_{side}';doc=docs[k];assert doc['sha']==sha
            raw=ctx[k]['raw_heads']['lk'] if k in ctx else None
            if k not in ctx:assert b not in ('A','B') or doc['arms']['shape'] in (None,b)
            record=dict(n=n,split=s,sha=sha,key=k,old=b,raw=raw,target=lk and lk['reference'],grades={})
            for name,(restore,agree) in models.items():
                y=grade(b,raw,doc['arms'],restore,agree);record['grades'][name]=y
                h=[(at,side,sha,y if c['dim']=='lk' else p['grades'][c['dim']])==(c['at'],c['side'],c['input_sha'],c['reference']) for c in cs]
                if name=='base': before=all(h)
                for split in ('all',s):
                    key=f'{mode}/{name}/{split}'
                    if mode=='auto':
                        stats[key].update(n=1,exact=int(all(h)),flat=sum(h),changed=int(b!=y))
                        if all(h)!=before:diff[key]['gain' if all(h) else 'loss'].append(n)
                    else:
                        for kk in (key,key+'/'+lk['reference']):
                            stats[kk].update(n=1,right=int(y==lk['reference']),gain=int(y==lk['reference']!=b),loss=int(b==lk['reference']!=y))
            (rows if mode=='auto' else given).append(record)
    assert stats['auto/base/all']['exact']==75 and stats['auto/base/all']['flat']==339
    save('原判与共同证据2x2.json',dict(stats=stats,changes=diff,rows=rows,given=given))
    for name in models:print(name,stats[f'auto/{name}/all'],stats[f'given/{name}/all'],diff[f'auto/{name}/development'],diff[f'auto/{name}/validation'])
if __name__=='__main__':run()
