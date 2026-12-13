from collections import Counter,defaultdict
from 核对换选后的真实下游 import DL,Context,HERE,ROOT,STUDY,DIMS,assess,digest,market_veto,rate_closed_prefix,read,save


def score(meta,cases,cells):
    counts=defaultdict(Counter);groups=defaultdict(Counter);by_case={}
    for m in meta:
        n=m['n'];p=cases[str(n)];cl=[p['bar'],p['direction'],p['entry_sha']]
        hits={d:cl==[c['at'],c['side'],c['input_sha']] and p['grades'][d]==c['reference'] for d,c in cells[n].items()}
        dl=cells[n]['dl'];out=dict(n=1,entry=cl==[dl['at'],dl['side'],dl['input_sha']],whole=all(hits.values()),
                                   flat=sum(hits.values()),items=len(hits),group=p['group']==m['group'])
        for i,d in enumerate(DIMS,1):
            eligible=all(v in hits for v in DIMS[:i])
            out['n_'+d]=eligible;out[d]=eligible and all(hits[v] for v in DIMS[:i])
        for split in ('all',m['split']):counts[split].update(out)
        groups[m['group']].update(n=1,correct=out['group']);by_case[n]=out
    return counts,groups,by_case


def main():
    base=read(HERE/'同一启动三票换选的完整180例.json')
    picks=read(HERE/'累计推进确认和父结构外沿的市场选择.json')
    raw=read(STUDY.parents[1]/'GT独立判图/20261120_全库复判/读图行情.json')
    windows=read(ROOT/'DL直接启动量与旧评级依赖/context_measurements.json')
    bands=read(ROOT/'DL同价带跨九十根证据/market_facts.json')
    models=read(DL/'按冻结来源的交易日判读系数.json');profiles=read(STUDY/'learned-events.json')
    pool={r['n']:r for r in read(ROOT/'PT与LK分别修正及联合修正的实际收益/两个入口口径的真实四臂.json')['rows']}
    cells=defaultdict(dict)
    for c in read(STUDY/'full-visits-cells.json'):cells[c['n']][c['dim']]=c
    meta=read(HERE/'正式180例清单.json');out={};trace={}
    for m in meta:
        n=m['n'];k=str(n);p=base[k];z=picks[k];pt=z['picks']['parent'];ds=raw[k];at,s,sha=pt
        ctx=Context.freeze(ds,at,s)
        assert digest(ds)==m['sha'] and digest(ctx.dataset)==sha and z['base']==[p['bar'],p['direction'],p['entry_sha']]
        if pt==z['base']:
            out[k]=p;continue
        key=f'{n}/{at}_{s}';facts=windows[key]['roles'];band=bands[key]
        assert pool[n]['clock']==pt and windows[key]['input_sha']==band['input_sha']==sha
        receipt=pool[n]['arms']['给可达入口']['无干预']
        grades=receipt['grades'].copy()
        veto=market_veto(ctx,facts['spans'],facts['facts']['counts'],band['facts'].get('selected_band'),models[profiles[k]['profile']]['成交量'],'成交量')
        assert not(veto['apply'] and grades['dl']=='S')
        ty=rate_closed_prefix(ctx.dataset['bars'],s,grades['ty'])
        assert ty==grades['ty'],(n,ty,grades['ty'])
        new=dict(bar=at,direction=s,entry_sha=sha,grades=grades,group=receipt['group'])
        terminal=assess(ds,new,facts['spans']['selected_structure'],veto['end'])
        if terminal.get('middle'):new['group']='近2周有机会'
        out[k]=new;trace[k]=dict(pt=pt,source_sha=m['sha'],veto=veto,terminal=terminal,grades=grades,old_group=receipt['group'],new_group=new['group'])
    save('累计推进父窗外沿的完整180例.json',out)
    before,_,a=score(meta,base,cells);after,groups,b=score(meta,out,cells)
    changes={field:[dict(n=n,delta=b[n][field]-z[field]) for n,z in a.items() if b[n][field]!=z[field]] for field in ('dl','whole','flat','group')}
    assert before['all']['dl']==136 and after['all']['dl']==138
    save('累计推进父窗外沿的全链得失与回执.json',dict(before=before,after=after,groups=groups,changes=changes,traces=trace))
    print({k:dict(z) for k,z in after.items()});print(changes)


if __name__=='__main__':main()
