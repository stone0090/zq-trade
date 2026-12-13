"""Test shortage of trials at a later price the terminal entry body was the first to clear."""
from collections import Counter
from pathlib import Path
from statistics import median
import runpy

HERE=Path(__file__).resolve().parent
TARGET=HERE.parent
SOURCE=TARGET/'C档启动从旧位外侧/开发检验.py'
old=runpy.run_path(str(SOURCE))
scope,guard=old['scope'],old['guard']
normalize,measure=(old[k] for k in ('normalize','measure'))
Context,candidate_windows,admitted_visits=(old[k] for k in ('Context','candidate_windows','admitted_visits'))
BASE=TARGET/'研究库完整增量-advanced-outer.json'


def rows(role):
    p=TARGET/'C档启动从旧位外侧'/(role+'新外沿整链.json')
    assert scope.sha(p)==scope.read(BASE)['proof_files'][role]
    changes=scope.read(p)['changed']
    for row,prior,reading in old['rows'](role):
        i=row['id']
        yield row,changes.get(i,prior),None if i in changes else reading


def evidence(data,p,reading):
    at,side=p['bar'],p['direction']
    a,z=reading['prelaunch']
    start=reading['launch']
    assert z<start<=at
    if start==at:
        return None,'single_launch_body'
    ctx=Context.freeze(data,at,side)
    assert scope.scope.digest(ctx.dataset)==p['entry_sha']
    s=1 if side=='long' else -1
    lo,hi=sorted(s*v for v in reading['band'])
    bars=normalize(ctx.dataset['bars'],side)
    unit=median(b['High']-b['Low'] for b in bars[max(a,z-63):z+1])
    if unit<=0:
        return None,'invalid_market_unit'
    if not bars[-1]['Open']<=lo<=hi<bars[-1]['Close']:
        return None,'native_band_not_fully_traversed_by_entry_body'
    running=bars[start:at]
    # Earlier launch bars advanced toward the selected edge without reaching it.
    # Never count any launch K line as a completed old retest.
    if any(b['High']>=lo or b['Close']<=b['Open'] for b in running):
        return None,'earlier_launch_bars_reach_edge_or_reverse'
    frontier=(max(bars[-1]['Open'],max(b['High'] for b in running)),bars[-1]['Close'])
    assert frontier[0]<=lo<frontier[1]
    starts=sorted({a,*[x for x,end in candidate_windows(ctx,[a,z]) if end==z]},reverse=True)
    max_count=0
    found=[]
    for left in starts:
        obs=bars[left:z+1]
        for quote in old['probes'](obs,*frontier):
            hist,pending=admitted_visits(measure(obs,quote,unit))
            count=len(hist)+bool(pending)
            if count>=3:
                return None,'some_price_has_three_observations'
            if count>max_count and hist:
                found=dict(window=[left,z],band=sorted(s*v for v in quote),
                           prior_peaks=[left+t['peak'] for t in hist],retired=[left+t['away'] for t in hist],
                           pending=left+pending['first'] if pending else None)
            max_count=max(max_count,count)
    if not found:
        return None,'no_demonstrable_completed_round_on_outer'
    return dict(frontier=sorted(s*q for q in frontier),support=found,max_visits=max_count,
                native_band=reading['band'],starts=starts,entry=at,start_of_launch=start),'fewer_than_three_at_later_actual_outer'


def run():
    counts=Counter()
    cases={}
    for row,p,reading in rows('development'):
        if not reading or p['grades']['pt'] not in ('A','B'):
            continue
        proof,reason=evidence(row['dataset'],p,reading)
        ref=next((v['reference'] for v in row['reference']['cells'] if v['dim']=='pt' and
                  (v['at'],v['side'],v['input_sha'])==guard['point'](p)),None)
        counts[reason]+=1
        counts['by_reference/'+reason+'/'+str(ref)]+=1
        if proof:
            cases[row['id']]=dict(proof=proof, symbol=row['dataset']['symbol'],reference=ref,prior=p['grades']['pt'])
        if proof or ref=='C':
            print(row['dataset']['symbol'],ref,reason,proof,flush=True)
    scope.save_once(HERE/'开发末根外沿-三轮.json',dict(scope=scope.sha(scope.ACTIVE),role='development',base=scope.sha(BASE),
        source=scope.sha(Path(__file__)),counts=dict(counts),cases=cases))
    print(dict(counts),flush=True)


if __name__=='__main__':
    run()
