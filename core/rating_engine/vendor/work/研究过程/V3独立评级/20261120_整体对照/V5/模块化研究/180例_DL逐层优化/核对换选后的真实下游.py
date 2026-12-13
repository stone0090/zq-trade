import sys
from collections import Counter,defaultdict
from 核验自动DL import HERE, ROOT, STUDY, read, save, Context, digest, DIMS
DL=ROOT/'DL所有足长窗与实际第九十根分开核验'
TY=ROOT/'TY同次启动的价带与整理后两次反向收线'
LAST=ROOT/'末根机会_早次准备反向失守后回到原区间'
sys.path[:0]=[str(DL),str(TY),str(LAST)]
from 市场输入的联合核验与自动回执 import market_veto
from 相邻试价的市场模块 import rate_closed_prefix
from 原准备失守与末根收复 import assess


def main():
    base=read(TY/'相邻反向试价自动182例.json')
    picks=read(HERE/'相邻外沿的实际市场选择.json')
    market=read(STUDY.parents[1]/'GT独立判图/20261120_全库复判/读图行情.json')
    roles=read(ROOT/'DL直接启动量与旧评级依赖/context_measurements.json')
    bands=read(ROOT/'DL同价带跨九十根证据/market_facts.json')
    models=read(DL/'按冻结来源的交易日判读系数.json')
    folds=read(STUDY/'learned-events.json')
    pool={r['n']:r for r in read(ROOT/'PT与LK分别修正及联合修正的实际收益/两个入口口径的真实四臂.json')['rows']}
    candidate={}; traces={}
    for k,pick in picks.items():
        assert pick['old']==[base[k]['bar'],base[k]['direction']]
        if pick['old']==pick['new']:
            candidate[k]=base[k];continue
        at,side=pick['new']; ds=market[k]; ctx=Context.freeze(ds,at,side)
        sha=digest(ctx.dataset);clock=[at,side,sha];key=f'{k}/{at}_{side}'
        assert pool[int(k)]['clock']==clock
        prior=pool[int(k)]['arms']['给可达入口']['无干预']
        assert roles[key]['input_sha']==bands[key]['input_sha']==sha
        w=roles[key]['roles'];f=folds[k]['profile']
        veto=market_veto(ctx,w['spans'],w['facts']['counts'],bands[key]['facts']['selected_band'],models[f]['成交量'],'成交量')
        grades=prior['grades'].copy()
        assert not veto['apply'] or grades['dl']!='S','补算否决下游'
        ty=rate_closed_prefix(ctx.dataset['bars'],side,grades['ty'])
        assert ty==grades['ty'],'须执行 TY 变化的实际下游'
        p=dict(bar=at,direction=side,entry_sha=sha,grades=grades,group=prior['group'])
        terminal=assess(ds,p,w['spans']['selected_structure'],veto['end'])
        if terminal.get('middle'):p['group']='近2周有机会'
        candidate[k]=p;traces[k]=dict(clock=clock,veto=veto,ty=ty,terminal=terminal,prior=prior['grades'])
    save('相邻外沿候选完整180例.json',candidate);save('两个新入口的下游核验.json',traces)
    refs=defaultdict(dict)
    for c in read(STUDY/'full-visits-cells.json'):refs[c['n']][c['dim']]=c
    scores=defaultdict(Counter)
    for m in read(HERE/'正式180例清单.json'):
        n=m['n'];k=str(n);p=candidate[k]
        clock=[p['bar'],p['direction'],p['entry_sha']]
        hits={d:clock==[c['at'],c['side'],c['input_sha']] and p['grades'][d]==c['reference'] for d,c in refs[n].items()}
        for split in ('all',m['split']):
            s=scores[split];s.update(n=1,flat=sum(hits.values()),items=len(hits),exact=all(hits.values()),group=m['group']==p['group'])
            for j,d in enumerate(DIMS):
                if all(v in hits for v in DIMS[:j+1]):
                    s['pass_'+d]+=all(hits[v] for v in DIMS[:j+1])
    save('相邻外沿完整评分.json',scores);print(dict(scores),list(traces))
if __name__=='__main__':main()
