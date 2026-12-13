"""Find an already released 90-bar edge before a fully separated continuation gap."""
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path

from 收线右侧时间对照 import HERE, FILES, inputs

HISTORY = 90


def released_first(bars, selected, side):
    """Return the first closed release only when it stayed outside one known rail."""
    if selected<=HISTORY+2:
        return None
    sign=1 if side=='long' else -1
    high,low=('High','Low') if sign==1 else ('Low','High')
    highs=[sign*bar[high] for bar in bars[:selected+1]]
    lows=[sign*bar[low] for bar in bars[:selected+1]]
    opens=[sign*bar['Open'] for bar in bars[:selected+1]]
    closes=[sign*bar['Close'] for bar in bars[:selected+1]]
    # The newer candle must be continuation beyond traded prices,
    # demonstrable at its opening without seeing its close.
    if lows[selected]<=highs[selected-1] or closes[selected]<=opens[selected]:
        return None
    first=max(HISTORY,selected-HISTORY+1)
    winners=[]
    for i in range(first,selected-2):
        edge=max(highs[i-HISTORY:i])
        if not opens[i]<=edge<closes[i]<lows[selected]:
            continue
        # An entire late gap beyond the release candle cannot be its
        # first crossing if the earlier phase already paid beyond the rail.
        if lows[selected]<=highs[i]:
            continue
        ensuing=closes[i+1:selected]
        if min(ensuing)<=edge or min(ensuing)>=closes[i] or max(ensuing)>highs[i]:
            continue
        if min(opens[i+1:selected])<=edge:
            continue
        winners.append(dict(at=i,side=side,edge=edge,close=closes[i],
                            pre_gap_range=[min(ensuing),max(ensuing)],gap=lows[selected]-highs[selected-1]))
    return winners[0] if len(winners)==1 else None


def main():
    result=defaultdict(Counter)
    reviewed=[]
    for r in inputs():
        a,s,_=r['old']
        goal=tuple(r['label'][:2])
        proposal=released_first(r['chart']['bars'],a,s)
        next_=(proposal['at'],s) if proposal else (a,s)
        group='development' if r['scope']=='development' else 'independent'
        stats=result[group]
        stats['n']+=1
        stats['before']+=(a,s)==goal
        stats['after']+=next_==goal
        stats['nominated']+=proposal is not None
        stats['gains']+=(a,s)!=goal==next_
        stats['losses']+=(a,s)==goal!=next_
        if proposal:
            reviewed.append(dict(id=r['id'],symbol=r['chart']['symbol'],group=group,
                                 before=(a,s),after=next_,reference=goal,truth=r['label'][2],proof=proposal))
    target=HERE/'足长外沿后的缺口承接预检.json'
    with target.open('x') as f:
        json.dump(dict(stats=result,rows=reviewed,source={
            str(x):sha256(x.read_bytes()).hexdigest() for x in (Path(__file__),*FILES)}),
            f,ensure_ascii=False,allow_nan=False,indent=2)
    print({k:dict(v) for k,v in result.items()},flush=True)
    for row in reviewed:
        print(row['symbol'],row['group'],row['before'],row['after'],row['reference'],row['truth'])


if __name__=='__main__':
    main()
