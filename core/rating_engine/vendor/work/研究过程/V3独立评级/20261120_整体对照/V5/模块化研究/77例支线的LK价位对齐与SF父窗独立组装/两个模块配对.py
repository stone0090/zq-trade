from pathlib import Path
from collections import Counter,defaultdict
import json

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
LK=ROOT/'LK相同正反模板的轮廓与回撤事实'
SF=ROOT/'SF用一级结构训练整窗内的最高动作分'
STUDY=ROOT.parents[1]

def read(p):return json.loads(Path(p).read_text())
def save(name,obj):
    p=HERE/name
    if p.exists():assert read(p)==json.loads(json.dumps(obj))
    else:p.write_text(json.dumps(obj,ensure_ascii=False,indent=2,allow_nan=False))

def main():
    base=read(LK/'复核整段与局部自动182例.json')
    lk={r['n']:r.get('new') for r in read(LK/'平移价格原点的分项与整例.json')['rows']['auto']}
    for n,row in read(LK/'补齐原始字母后的预检.json')['details'].items():lk[int(n)]=row['after']
    sf={r['n']:r for r in read(SF/'182例实际时点仅替换SF的对照.json')['records']}
    cells=defaultdict(list)
    for c in read(STUDY/'full-visits-cells.json'):cells[c['n']].append(c)
    meta={m['n']:m for m in read(STUDY/'manifest.json')}
    stats=defaultdict(Counter);changes=defaultdict(list);rows=[]
    for n,g in sorted(base.items(),key=lambda v:int(v[0])):
        n=int(n);assert lk[n] is not None and sf[n]['entry_sha']==g['entry_sha']
        ordinary=g['grades'];arms={}
        assert lk[n]==ordinary['lk'] or {lk[n],ordinary['lk']}=={'A','B'}
        for name,a,b in [('base',False,False),('LK',True,False),('SF',False,True),('both',True,True)]:
            y=dict(ordinary)
            if a:y['lk']=lk[n]
            if b and sf[n].get('first'):y['sf']='1st'
            hits= [(c['at'],c['side'],c['input_sha'],c['reference'])==(g['bar'],g['direction'],g['entry_sha'],y[c['dim']]) for c in cells[n]]
            arms[name]=dict(grades=y,exact=all(hits),flat=sum(hits))
            for s in ('all',meta[n]['split']):
                stats[name+'/'+s].update(n=1,exact=int(all(hits)),flat=sum(hits))
                if all(hits)!=arms['base']['exact']:changes[name+'/'+s+('/gain' if all(hits) else '/loss')].append(n)
        rows.append(dict(n=n,at=g['bar'],side=g['direction'],sha=g['entry_sha'],affected=ordinary!=arms['both']['grades'],arms=arms))
    save('四格整例预检.json',dict(stats=stats,changes=changes,rows=rows))
    print(dict(stats),dict(changes));print('affected',[(r['n'],[d for d in ('lk','sf') if r['arms']['base']['grades'][d]!=r['arms']['both']['grades'][d]]) for r in rows if r['affected']])
if __name__=='__main__':main()
