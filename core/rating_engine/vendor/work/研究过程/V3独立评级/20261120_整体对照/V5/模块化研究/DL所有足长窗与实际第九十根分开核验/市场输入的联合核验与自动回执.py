from collections import Counter,defaultdict
from pathlib import Path
import sys
from 第九十根和足长窗的联合否决 import (HERE,ROOT,STUDY,SOURCE,compute,read,save,compare,Context,digest,measure_entry,decide)

def market_veto(ctx,spans,counts,band,model,arm):
    bars=ctx.dataset['bars']
    end=ctx.at-int(measure_entry(bars,ctx.side)['proposal_bars'])
    q=end-89
    day=compute(bars,q,end)
    supports={k:compare(ctx,spans,end,band,spans[k][0]) for k,c in counts.items() if c>=90}
    veto=bool(supports) and all(row['order'] is False for row in supports.values())
    keep,apply=decide(dict(veto=veto),day['arms'][arm] if day else None,model)
    return dict(end=end,q=q,all_long_rejected=veto,query_keep=keep,apply=apply,supports=supports)

def main():
    base=read(ROOT/'公共入口_反向候选能否收复前一次启动/实体逆侧复核自动182例.json')
    meta={r['n']:r for r in read(STUDY/'manifest.json')}
    ds=read(SOURCE/'读图行情.json');folds=read(STUDY/'learned-events.json')
    models=read(HERE/'按冻结来源的交易日判读系数.json')
    records=read(HERE/'182份同钟判读.json')
    choices={};output={};sources={}
    for r in records:
        n=r['n'];k=str(n);p=base[k];w=r['window'];at,side,sha=r['clock']
        assert [p['bar'],p['direction'],p['entry_sha']]==r['clock'] and digest(ds[k])==r['source_sha']==meta[n]['sha']
        ctx=Context.freeze(ds[k],at,side)
        assert digest(ctx.dataset)==sha
        model=models[folds[k]['profile']]['成交量']
        v=market_veto(ctx,w['spans'],w['counts'],w['band'],model,'成交量')
        assert v['supports']==w['supports'] and v['apply']==r['decisions']['两项成交量']
        active=v['apply'] and p['grades']['dl']=='S'
        choices[k]=dict(clock=r['clock'],input_grade=p['grades']['dl'],decision=v,active=active)
        if not active:
            output[k]=p;sources[k]='82例版同一自动回执'
            continue
        path=ROOT/f'DL同钟十二个错判的当前真实下游/仅改DL_{n}.json'
        z=read(path)
        assert z['clock']==r['clock'] and z['source_sha']==r['source_sha'] and z['old']==p['grades']
        assert z['wanted']=='C' and z['grades']['dl']=='C' and z['calls']
        assert all(c['after']['dl']=='C' for c in z['calls']) and all(z['grades'][d]=='不适用' for d in z['grades'] if d!='dl')
        sources[k]=str(path.relative_to(ROOT))
        output[k]=dict(bar=at,direction=side,entry_sha=sha,grades=z['grades'],group=z['group'],research_variant='existing_count_windows_and_volume_day_veto',reused_from=sources[k])
    assert len(output)==182
    save('成交量对照的市场决策.json',choices);save('成交量对照的真实下游来源.json',sources)
    save('成交量对照逐例实际结果.json',output)
    print('active',[k for k,v in choices.items() if v['active']])
if __name__=='__main__':main()
