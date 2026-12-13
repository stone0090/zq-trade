"""Apply a market-only clock decision ahead of the isolated V5 dependency chain."""
from pathlib import Path
import sys
from unittest.mock import patch
import numpy as np
from scripts.v3_benchmark.modular_v5 import research_runtime_v10
from scripts.v3_benchmark.modular_v5 import clock_measured_gate as clocks
from scripts.v3_benchmark.modular_v5.contracts import Context
from scripts.v3_benchmark.modular_v5.pt_market_input import PTMarketInput

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'PT穿回旧价带后的重新测试'))
from pt_return_retest import predict as previous_predict

VERSION='v5-research-clock-prior-band-outer-high'


def choose(data,coords,order,selector):
    original=int(order[0])
    at,side=coords[original][:2]
    if side!='long': return original,dict(reason='prior_long_object_unavailable')
    engine=PTMarketInput()
    def measure(k):
        return engine.produce(Context.freeze(data,k,side),selector)
    obj=measure(at)
    current=obj.facts.get('selected_band')
    if current is None: return original,dict(reason='missing_current_band')
    bars=data['bars']
    for j in order:
        i=int(j);k,d=coords[i][:2]
        if k>=at or d!=side:continue
        upper=min(bars[at]['Open'],min(b['Close'] for b in bars[k:at+1]))
        if max(bars[k]['Open'],current[0])>=upper:continue
        first=measure(k)
        band=first.facts.get('selected_band')
        if band is None or max(band[0],current[0])>min(band[1],current[1]) or not bars[k]['Open']<=band[1]<upper:continue
        start,end=first.spans['reaction_window']
        cap=max((b['High'] for b in bars[start:end+1]),default=None)
        crossed=(cap is not None and cap>band[1] and max(b['Close'] for b in bars[k:at])<=cap and bars[at]['Open']<=cap<bars[at]['Close'])
        return (original if crossed else i),dict(reason='new_outer_high' if crossed else 'prior_cross_retained',
            early=k,late=at,band=band,current_band=current,cap=cap,parent=[start,end],earliest_retained_close=upper)
    return original,dict(reason='no_earlier_qualifying_cross')


def market_predict(snapshot,bundle,head):
    ds=snapshot['dataset'];coords,X=clocks.proposals(ds)
    Z=clocks.enrich(ds,coords,X)
    base=bundle.previous.previous.previous.previous
    old=base.original[0]['locator'].predict_proba(X)
    new=head.predict_proba(Z)
    gate=clocks.choose(old,new,Z[:,-1])
    prob=new if gate['apply_augmented'] else old
    order=np.argsort(-prob[:,1],kind='stable')
    assert order[0]==gate['index']
    picked,receipt=choose(ds,coords,order,base.pt['selector'])
    # Existing executor expects argmax. This array carries the deterministic selection, not a confidence estimate.
    choice=np.zeros(prob.shape,dtype=float);choice[:,0]=1.;choice[picked]=[0.,1.]
    result=clocks.previous_predict(snapshot,clocks.install_clock(bundle,X,choice))
    assert [result['bar'],result['direction']]==list(coords[picked][:2])
    return {**result,'clock_evidence_gate':{**gate,'upstream_clock':list(coords[order[0]][:2]),'selected_clock':list(coords[picked][:2])},
            'outer_clock':receipt}


def predict(snapshot,bundle):
    with patch.object(research_runtime_v10,'predict_candidate',market_predict):
        result=previous_predict(snapshot,bundle)
    return {**result,'research_variant':VERSION}
