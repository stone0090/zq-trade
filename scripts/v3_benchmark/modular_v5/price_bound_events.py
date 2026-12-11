"""Unrated price-object event hypotheses from closed reaction-cache evidence.

No expected parent, launch, grade, case or reference clock enters assessment.
The cache's numerical band remains a hypothesis. Its lower/center/upper
events stay distinct; no event chooses a clock or certifies standard entry.
"""
from copy import deepcopy
import numpy as np
from .contracts import Context,ModuleResult,digest,MARKET_KEYS

VERSION='price_bound_event_hypotheses_v1'
EPS=1e-9


class ReactionEventLedger:
    def __init__(self,dataset,observations):
        if set(dataset)-MARKET_KEYS:raise ValueError('Frozen market only')
        self.dataset=dataset;self.rows={};self.prefixes={};self.verified={}
        allowed={'at','side','status','context_key','facts','spans','reused_from'}
        forbidden={'reference','grade','grades','target','targets','label','case_id','expected_clock','split'}
        for r in observations:
            if set(r)-allowed or forbidden.intersection(r['facts']):raise ValueError('Unrated market cache only')
            key=r['at'],r['side']
            if type(key[0]) is not int or key[1] not in ('long','short'):raise ValueError('Explicit market coordinate required')
            entries=self.rows.setdefault(key,[])
            if any(v==r for v in entries):raise ValueError('Duplicate identical price observation')
            entries.append(deepcopy(r))

    def prefix(self,at,side):
        key=at,side
        if key not in self.prefixes:self.prefixes[key]=Context.freeze(self.dataset,at,side)
        return self.prefixes[key]

    def source(self,at,side):
        return [v for r in self.rows.get((at,side),[]) if (v:=self.record_source(r)) is not None]

    def record_source(self,r):
        at,side=r['at'],r['side'];key=at,side,digest(r)
        if key in self.verified:return self.verified[key]
        ctx=self.prefix(at,side)
        if r['context_key']!=ctx.key:raise ValueError('Price cache belongs to another exact closed prefix')
        if r['status']!='measured':
            if r['facts'].get('value') is not None:raise ValueError('Missing price fact cannot have a numerical value')
            self.verified[key]=None;return None
        f=r['facts'];p=r['spans'].get('parent');band=f['selected_band'];center=f['selected_center'];pivots=f['selected_pivots']
        if p is None or len(p)!=2 or any(type(v) is not int for v in p) or not 0<=p[0]<=p[1]<at:raise ValueError('Raw parent must end before its binding candle')
        if len(band)!=2 or not np.isfinite([*band,center]).all() or not band[0]<center<band[1]:raise ValueError('Finite nonzero numerical band required')
        if len(pivots)<3 or pivots!=sorted(set(pivots)) or any(type(v) is not int or not p[0]<=v<=p[1] for v in pivots):raise ValueError('Original three reacted pivots must stay in their raw parent')
        unit=band[1]-band[0]
        for i in pivots:
            price=ctx.dataset['bars'][i]['High' if side=='long' else 'Low']
            if not band[0]-EPS*unit<=price<=band[1]+EPS*unit:raise ValueError('Cached pivots must reach this exact price band')
        binding_reach=ctx.dataset['bars'][at]['High' if side=='long' else 'Low']
        if (binding_reach<band[0]-EPS*unit if side=='long' else binding_reach>band[1]+EPS*unit):raise ValueError('Binding candle has not reached this cached price hypothesis')
        if f['measurement_cutoff']!=p[1] or f['candidate_at']!=at:raise ValueError('Price-evidence cutoff mismatch')
        end_ctx=self.prefix(p[1],side)
        identity=dict(side=side,parent=p,band=band,center=center,pivots=pivots,reaction_prefix_sha=digest(end_ctx.dataset))
        answer=dict(object_id=digest(identity),**identity,binding_at=at,binding_context_key=ctx.key)
        self.verified[key]=answer;return answer

    def object_events(self,context,obj):
        side=context.side;sign=1 if side=='long' else -1;unit=float(obj['band'][1]-obj['band'][0]);anchor=sign*obj['center'];bars=context.dataset['bars']
        def value(x):return round((sign*x-anchor)/unit,9)
        # Physical orientation: short favorable extrema are -Low, adverse -High.
        h=[value(b['High'] if sign>0 else b['Low']) for b in bars]
        l=[value(b['Low'] if sign>0 else b['High']) for b in bars]
        c=[value(b['Close']) for b in bars];o=[value(b['Open']) for b in bars]
        last=obj['pivots'][-1];end=obj['parent'][1];below=False;deep=False;retreat=None
        for i in range(last+1,end+1):
            below|=h[i]<-.5-EPS;deep|=min(l[last],l[i])<=-2.5+EPS
            if below and deep:retreat=i;break
        landmarks={}
        if retreat is not None:
            for name,level in [('lower',-.5),('center',0.),('upper',.5)]:
                touches=[];closes=[];body_passages=[];gap_passages=[];returns=[]
                for i in range(retreat+1,context.at+1):
                    previous=c[i-1]
                    if h[i]>=level-EPS:touches.append(i)
                    if c[i]>level+EPS:closes.append(i)
                    if o[i]<=level+EPS and c[i]>level+EPS:body_passages.append(i)
                    if previous<=level+EPS and o[i]>level+EPS:gap_passages.append(i)
                    if previous>level+EPS and c[i]<=level+EPS:returns.append(i)
                first=touches[0] if touches else None;age=None if first is None else context.at-first+1
                stop=None if first is None else min(context.at,first+2)
                body=[] if first is None else [float(sign*(bars[i]['Close']-bars[i]['Open'])) for i in range(first,stop+1)]
                gaps=[] if first is None else [float(sign*(bars[i]['Open']-bars[i-1]['Close'])) for i in range(first,stop+1)]
                landmarks[name]=dict(price=float(obj['center']+sign*level*unit),first_touch=first,first_close_beyond=closes[0] if closes else None,first_body_passage=body_passages[0] if body_passages else None,first_gap_open_beyond=gap_passages[0] if gap_passages else None,body_passages=body_passages,gap_passages=gap_passages,close_returns=returns,age_from_first_touch=age,within_first3=age is not None and age<=3,expired_first3=age is not None and age>3,body_span=None if first is None else [first,stop],bodies=body,gaps=gaps,body_sum_in_object_units=None if first is None else float(sum(body)/unit),first_touch_overlaps_raw_parent=first is not None and first<=end)
        return dict(**obj,retreat_complete=retreat,landmarks=landmarks,parent_independence_certified=False,PT_grade_certified=False,first_launch_certified=False,scope='First events after the cached last-pivot completed retreat for this numerical object. Parent and launch remain hypotheses; lower/center/upper are not interchangeable.')

    def assess(self,context):
        if context.parent is not None or context.launch is not None:raise ValueError('Expected bounds/launch forbidden')
        if len(context.dataset['bars'])!=context.at+1 or context.dataset['cutoff']!=context.dataset['bars'][-1]['time']:raise ValueError('Exactly closed assessment prefix required')
        if digest(context.dataset)!=digest(self.prefix(context.at,context.side).dataset):raise ValueError('Assessment/cache market mismatch')
        grouped={};available=0
        # Four recent bindings expose the fourth-bar expiry as well as the
        # first-three-bar window. This is a source horizon, not a new entry rule.
        for at in range(max(0,context.at-3),context.at+1):
            for obj in self.source(at,context.side):
                available+=1;key=obj['object_id']
                if key not in grouped:
                    result=self.object_events(context,obj);result['binding_sources']=[dict(at=at,context_key=obj['binding_context_key'])];grouped[key]=result
                else:grouped[key]['binding_sources'].append(dict(at=at,context_key=obj['binding_context_key']))
        hypotheses=[grouped[k] for k in sorted(grouped)]
        facts=dict(input_sha=digest(context.dataset),assessment_at=context.at,side=context.side,available_bindings=available,hypotheses=hypotheses,selection=None,eligibility_certified=False,scope='Market-only ungraded event hypotheses. No clock/grade selected. Missing source stays missing; continuous touches are not new pivots. Three body maximum is not a requirement to wait three bars.')
        return ModuleResult('dn',context.key,VERSION,'measured' if hypotheses else 'missing_evidence',facts,dict(assessment=[context.at,context.at])).validate(context)
