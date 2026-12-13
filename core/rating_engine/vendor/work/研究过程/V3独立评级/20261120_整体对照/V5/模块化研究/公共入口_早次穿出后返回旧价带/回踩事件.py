from core.rating_engine.paths import VENDOR_WORK_ROOT
from pathlib import Path
import json
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
STUDY=ROOT.parents[1]
SRC=(VENDOR_WORK_ROOT / '研究过程/GT独立判图/20261120_全库复判')
CUR=ROOT/'PT两次未及以前的同段测试'
PRE=ROOT/'公共入口_内沿与外侧旧高的两道障碍'

def read(p):return json.loads(p.read_text())

def seal(name,v):
    dest=HERE/name
    if dest.exists():
        assert read(dest)==v
    else:
        dest.write_text(json.dumps(v,ensure_ascii=False,indent=2))

def events(bars,early,late,band):
    lo,hi=band
    assert lo<=hi and 0<=early<late<len(bars)
    apart=touch=returned=None
    for k in range(early,late+1):
        low,high=bars[k]['Low'],bars[k]['High']
        if apart is None and low>hi:apart=k
        if k>early and low<=hi and high>=lo:
            if touch is None:touch=k
            if apart is not None and k>apart and returned is None:returned=k
    return dict(away=apart,touch=touch,returned=returned)

def run():
    from scripts.v3_benchmark.modular_v5.contracts import Context,digest
    choices=read(PRE/'仅行情收线和方向.json')
    actual=read(CUR/'实际自动全库.json')
    market=read(SRC/'读图行情.json')
    meta={str(v['n']):v for v in read(STUDY/'manifest.json')}
    objects=read(PRE/'行情价格候选与外高.json')
    out={}
    for n,c in choices.items():
        old=c['points']['outer']; original=c['points']['base']; p=actual[n]
        assert digest(market[n])==c['sha']==meta[n]['sha'] and old==[p['bar'],p['direction']]
        touch=separate=old; fact=None
        if old!=original:
            assert old[1]==original[1]=='long' and old[0]<original[0]
            obj=objects[f'{n}/{old[0]}_long']
            assert digest(Context.freeze(market[n],*old).dataset)==obj['sha']==p['entry_sha']
            fact=dict(band=obj['band'],**events(market[n]['bars'],old[0],original[0],obj['band']))
            if fact['touch'] is not None:touch=original
            if fact['returned'] is not None:separate=original
        out[n]=dict(sha=c['sha'],old=old,original=original,touch=touch,separate=separate,fact=fact)
    seal('全库市场选择与回踩坐标.json',out)
    registered=[
        (6,243,[47.7,47.7],True,[292]),(21,250,[51.7,52.15],True,[264,299]),
        (43,455,[5.69,5.70],True,[488]),(167,472,[42.8,43.2],True,[499]),
        (25,486,[261.5,262.2],False,[]),(44,479,[24.50,24.57],False,[]),
        (119,486,[51.5,51.6],False,[491]),(141,492,[8.21,8.27],False,[496]),
        (147,496,[11.0,11.15],False,[]),(171,494,[9.2,9.3],False,[498])]
    checked=[]
    for num,early,band,label,named in registered:
        n=str(num); bars=market[n]['bars'];ann=read(SRC/f'{num:03}_逐维精读.json')
        assert digest(ann)==meta[n]['annotation_sha']
        fact=events(bars,early,len(bars)-1,band)
        quotes={k:ann[k] for k in ('pt_note','dn_note','reason','group_note')}
        points=[dict(k=k,low=bars[k]['Low'],high=bars[k]['High'],close=bars[k]['Close'],
                     overlaps=bars[k]['Low']<=band[1] and bars[k]['High']>=band[0]) for k in named]
        checked.append(dict(n=num,source=meta[n]['cluster'],split=meta[n]['split'],early=early,end=len(bars)-1,
                            band=band,expected=label,fact=fact,named=points,notes=quotes))
    seal('给定旧带的正反回踩检验.json',checked)
    print('facts',[(r['n'],r['fact']['returned'],r['expected']) for r in checked])
    print('choices',[(n,r['fact']) for n,r in out.items() if r['fact']])
if __name__=='__main__':
    run()
