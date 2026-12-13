"""Keep the first paid crossing when later local rails are created within that release."""
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path

from 足长外沿后的缺口承接 import HERE, HISTORY, released_first
from 收线右侧时间对照 import FILES, inputs


def first_paid_break(bars, selected, side):
    # Restrict to price gaps first confirmed to be in an already running
    # phase by a nested retest. Recover the earlier owning release inside it.
    recognized=released_first(bars,selected,side)
    if recognized is None:
        return None
    sign=1 if side=='long' else -1
    outward='High' if sign==1 else 'Low'
    highs=[sign*b[outward] for b in bars[:selected+1]]
    opens=[sign*b['Open'] for b in bars[:selected+1]]
    closes=[sign*b['Close'] for b in bars[:selected+1]]
    known=recognized['at']
    start=max(HISTORY,selected-HISTORY+1)
    paid_end=min(opens[known+1:selected]+closes[known+1:selected])
    for i in range(known,start-1,-1):
        rail=max(highs[i-HISTORY:i])
        if opens[i]<=rail<closes[i] and rail<paid_end:
            recognized=dict(recognized,at=i,own_rail=rail,intermediate=known,paid_floor=paid_end)
        paid_end=min(paid_end,opens[i],closes[i])
    return recognized


def main():
    aims=list(inputs())
    totals=defaultdict(Counter)
    reports=[]
    for r in aims:
        a,s,_=r['old']
        subject=r['chart']
        result=first_paid_break(subject['bars'],a,s)
        group='development' if r['scope']=='development' else 'independent'
        t=totals[group]
        target=tuple(r['label'][:2])
        old=(a,s)
        proposed=(result['at'],s) if result else old
        t.update(n=1,before=target==old,after=target==proposed,eligible=result is not None,
                 gains=target==proposed!=old,losses=target==old!=proposed)
        if result:
            reports.append(dict(symbol=subject['symbol'],group=group,before=old,after=proposed,
                                expected=target,grade=r['label'][-1],proof=result))
    folder=HERE/'缺口接续新图'
    raw=folder/'行情输入.json'
    for r in json.loads(raw.read_text()):
        a=r['at']
        s=r['direction']
        proof=first_paid_break(r['prefix']['dataset']['bars'],a,s)
        reports.append(dict(symbol=r['symbol'],group='new',before=(a,s),first_proposed=r['earlier'],proof=proof))
    with (HERE/'缺口重新跨轨预检.json').open('x') as f:
        json.dump(dict(stats=totals,rows=reports,files={str(p):sha256(p.read_bytes()).hexdigest()
               for p in (Path(__file__),raw,*FILES)}),f,ensure_ascii=False,allow_nan=False,indent=2)
    print({k:dict(v) for k,v in totals.items()})
    for r in reports:
        print(r['symbol'],r['group'],r['before'][0]+1,r['proof']['at']+1 if r['proof'] else None)


if __name__=='__main__':
    main()
