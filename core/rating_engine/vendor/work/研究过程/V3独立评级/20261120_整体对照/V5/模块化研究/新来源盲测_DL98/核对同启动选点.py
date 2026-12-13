from 市场选点前半段 import *
from 同次启动共同选点 import prepare_votes,choose
from 研究范围 import MARKET,OUT
from threadpoolctl import threadpool_limits


def training_data():
    reg=ROOT/'DL整理数到启动前还是评估收线/冻结父窗右端与源外选择.json'
    ends={r['n']:r['end'] for r in read(reg)['rows']}
    ends.update({int(k):z['end'] for k,z in read(H/'表外二十六例整理计数右端.json').items() if z['end'] is not None})
    refs={r['n']:r for r in read(H/'全180例给定入口的DL逐级核验.json')['rows']}
    return refs,ends


def main():
    meta=scope('development');market=read(MARKET);refs,ends=training_data()
    menus=read(ROOT/'当前定位覆盖与排序复核/sealed_market_choices.json')
    fold=read(H/'全收线仅行情选择与训练来源.json')['evidence']
    flat=read(H/'跨日无实体候选完整180例.json');back=read(H/'晚次收回的全链探索候选180例.json');out=read(H/'同一启动三票换选的完整180例.json')
    models={};errors=[];changed=0
    def pt(z):return z['bar'],z['direction']
    for m in meta:
        k=str(m['n']);ds=market[k];menu=menus[k].copy();a=pt(flat[k]);b=pt(back[k]);pred=b
        if a==b==tuple(menu['selected']):
            starts=[t+1-int(measure_entry(ds['bars'][:t+1],s)['proposal_bars']) for t,s,*_ in menu['coords']]
            origin=starts[[c[:2] for c in menu['coords']].index(list(b))]
            if sum(c[1]==b[1] and i==origin for c,i in zip(menu['coords'],starts))>1:
                ids=tuple(fold[k]['training'])
                if ids not in models:models[ids]=prepare_votes(ids,meta,market,menus,refs,ends)
                menu['original16']=read(ROOT/f"入口启动前原父窗长度/market_facts/{m['n']:03}.json")['original16']
                pred=choose(ds,menu,starts,a,b,models[ids])
        changed+=pred!=b
        if pred!=pt(out[k]):errors.append([m['n'],pred,pt(out[k])])
    summary=dict(n=len(meta),changed=changed,errors=errors)
    (OUT/'同启动三票的旧开发集复现.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2))
    print(summary)
if __name__=='__main__':
    with threadpool_limits(limits=1):main()
