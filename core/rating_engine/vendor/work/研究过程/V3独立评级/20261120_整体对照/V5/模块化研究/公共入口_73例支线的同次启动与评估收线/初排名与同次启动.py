from collections import Counter
from pathlib import Path
import sys,json
from scripts.v3_benchmark.modular_v5.contracts import digest
here=Path(__file__).resolve().parent
root=here.parent
prev=root/'DL同价触及的来向与退离时刻'
def read(p): return json.loads(Path(p).read_text())
def save(name,obj):
    dest=here/name
    if dest.exists(): assert read(dest)==obj
    else: dest.write_text(json.dumps(obj,ensure_ascii=False,indent=2))
def run():
    stage=read(prev/'73例实际自动入口可达性.json')
    docs=read(root/'当前定位覆盖与排序复核/sealed_market_choices.json')
    firsts=read(root/'公共入口_启动首根与评估收线的独立可达性/全候选市场首根.json')
    named={v['n']:v for v in read(root/'公共入口_启动首根与评估收线的独立可达性/给定首根的收线与全池选择.json')['rows']}
    old={v['n']:v for v in read(root/'公共入口_同来源隔离的竞争收线训练/当前67例的入口可达与参考前缀回执.json')}
    rows=[]
    for s in stage['rows']:
        n=s['n'];doc=docs[str(n)];first=firsts[str(n)]
        assert digest(doc['coords'])==first['coords_sha'] and first['sha']==doc['market_sha']
        order=doc['order']; pts=[v[:2] for v in doc['coords']]
        assert len(set(map(tuple,pts)))==len(pts) and sorted(order)==list(range(len(pts)))
        i=pts.index(s['chosen'])
        ref=s['target'][0][:2] if len(s['target'])==1 else None
        j=pts.index(ref) if ref in pts else None
        rs=named.get(n)
        reg=rs['reference_launch'] if rs and rs['status']=='explicit_first_launch' and rs['ref']==ref else []
        sr, tr=first['start'][i],first['start'][j] if j is not None else None
        row=dict(**s,actual_rank=order.index(i)+1,raw_target_rank=order.index(j)+1 if j is not None else None,
                 chosen_first=sr,target_first=tr,registered=reg,raw_top=pts[order[0]],same_direction=bool(ref and ref[1]==s['chosen'][1]),
                 offset=ref[0]-s['chosen'][0] if ref else None,
                 same_first=j is not None and ref[1]==s['chosen'][1] and sr==tr and sr<=min(ref[0],s['chosen'][0]),
                 old_exact_at_ref=(old[n]['at_target'] or {}).get('exact'))
        rows.append(row)
    save('42例原排名与首根归属.json',rows)
    group=[r for r in rows if r['state']=='present']
    assert len(group)==42
    for split in ('all','development','validation'):
        g=[r for r in group if split=='all' or r['split']==split]
        print(split,len(g),'top2/3/5',*[sum(r['raw_target_rank']<=k for r in g) for k in (2,3,5)],
              'same machine',sum(r['same_first'] for r in g),'adjacent',sum(r['same_direction'] and abs(r['offset'])==1 for r in g))
    for r in group:
        if r['same_first'] or r['registered']:
            print(r['n'],r['split'][:3],r['chosen'],r['offset'],r['raw_target_rank'],r['chosen_first'],r['target_first'],r['registered'],r['old_exact_at_ref'])
if __name__=='__main__':run()
