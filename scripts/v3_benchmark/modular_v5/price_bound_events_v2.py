"""Separate directional reach from actual range contact without replaying v1.

A gap may reach/pass a quote without touching it. Existing body/gap dates and
the original capped window stay unchanged; a later contact cannot restart it.
"""
from copy import deepcopy
from dataclasses import asdict
from .contracts import ModuleResult,digest
from .price_bound_events import ReactionEventLedger as PreviousLedger,EPS,VERSION as PREVIOUS

VERSION='price_bound_event_hypotheses_v2_explicit_range_contact'


def upgrade(context,record):
    raw=asdict(record) if isinstance(record,ModuleResult) else deepcopy(record)
    if raw['algorithm']!=PREVIOUS or raw['grade'] is not None or raw['context_key']!=context.key or raw['facts']['input_sha']!=digest(context.dataset):raise ValueError('Exact closed ungraded v1 measurement required')
    if len(context.dataset['bars'])!=context.at+1:raise ValueError('Closed prefix required')
    prior_sha=digest(raw);result=deepcopy(raw);bars=context.dataset['bars'];sign=1 if context.side=='long' else -1
    for obj in result['facts']['hypotheses']:
        unit=obj['band'][1]-obj['band'][0];center=sign*obj['center'];retreat=obj['retreat_complete']
        for name,v in obj['landmarks'].items():
            level={'lower':-.5,'center':0.,'upper':.5}[name];contacts=[]
            for i in range(retreat+1,context.at+1):
                b=bars[i];high=round((sign*b['High' if sign>0 else 'Low']-center)/unit,9);low=round((sign*b['Low' if sign>0 else 'High']-center)/unit,9)
                if low<=level+EPS and high>=level-EPS:contacts.append(i)
            v['first_directional_reach']=v.pop('first_touch');v['age_from_first_directional_reach']=v.pop('age_from_first_touch');v['first_reach_overlaps_raw_parent']=v.pop('first_touch_overlaps_raw_parent')
            v['range_contacts']=contacts;v['first_range_contact']=contacts[0] if contacts else None;v['age_from_first_range_contact']=None if not contacts else context.at-contacts[0]+1
            v['window_basis']='first_directional_reach; later range contact never resets the capped3body window'
    result['algorithm']=VERSION;result['facts']['previous_measurement_sha']=prior_sha;result['facts']['scope']='Closed ungraded price-object events. Directional reach, actual range contact, gap and body passage are separate. First3 window is not an entry/DN/parent certificate; no clock is selected.'
    return ModuleResult(**result).validate(context)


class ReactionEventLedger(PreviousLedger):
    def assess(self,context):return upgrade(context,super().assess(context))
