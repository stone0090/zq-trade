"""M36 model event proposals: strict provenance, no repaired JSON or GT credit."""
import json
from typing import Literal
from pydantic import BaseModel,ConfigDict,Field,model_validator
from web.services.scan_joint_m35.geometry import BRANCH_EVENTS
from web.services.intent_research import digest
VERSION='chart-event-proposal-m36-v1'
class Strict(BaseModel):
    model_config=ConfigDict(extra='forbid',allow_inf_nan=False,strict=True)
class Event(Strict):
    kind:Literal['structure','test','squeeze','startup','confirmation','prior_breakout','run','return','reaction','lean','concentration','observation','prior_release','adjustment']
    start_bar_id:str|None
    end_bar_id:str|None
    status:Literal['observed','candidate','unknown']
    visual_reason:str=Field(min_length=1,max_length=1200)
    rule_ref:str|None
class Candidate(Strict):
    mode:Literal['standard','intent']
    direction:Literal['long','short']
    branch:str=Field(min_length=1,max_length=80)
    key_level:list[float]|None=Field(min_length=2,max_length=2)
    visual_reason:str=Field(min_length=1,max_length=2000)
    events:list[Event]=Field(max_length=16)
    unknowns:list[str]=Field(max_length=20)
    @model_validator(mode='after')
    def scope(self):
        if (self.mode,self.branch) not in BRANCH_EVENTS:raise ValueError('unsupported mode/branch')
        if self.branch=='stock_long_low_POC' and self.direction!='long':raise ValueError('stock-long exception cannot be short')
        return self
class Proposal(Strict):
    version:Literal['chart-event-proposal-m36-v1']
    source_input_sha256:str=Field(pattern=r'^[0-9a-f]{64}$')
    image_sha256:str=Field(pattern=r'^[0-9a-f]{64}$')
    chart_observation:str=Field(min_length=1,max_length=2000)
    candidates:list[Candidate]=Field(max_length=3)
    missing_evidence:list[str]=Field(max_length=25)

def parse(text,public,*,output_schema=None,rule_refs=None):
    def no_constants(value):raise ValueError('non-finite JSON constant:'+value)
    def unique(pairs):
        result={}
        for key,value in pairs:
            if key in result:raise ValueError('duplicate JSON field:'+key)
            result[key]=value
        return result
    raw=json.loads(text,parse_constant=no_constants,object_pairs_hook=unique)
    if output_schema is not None:
        # Accept only the exact published schema this strict model implements.
        # No general permissive validator or dependency installation is needed.
        if output_schema!=Proposal.model_json_schema():raise ValueError('frozen output schema differs from supported strict M36 contract')
    value=Proposal.model_validate(raw).model_dump()
    if rule_refs is not None:
        for candidate in value['candidates']:
            for event in candidate['events']:
                if event['rule_ref'] is not None and event['rule_ref'] not in rule_refs:raise ValueError('rule_ref absent from frozen generic references:'+event['rule_ref'])
    if value['source_input_sha256']!=public['source_input_sha256'] or value['image_sha256']!=public['image_sha256']:raise ValueError('model proposal source/image binding mismatch')
    return value

def annotation(candidate,public):
    """Translate only supplied identifiers, never invent missing bars/events."""
    ids={b['bar_id']:i for i,b in enumerate(public['bars'])};events={};refs={};pending=[]
    for event in candidate['events']:
        a,b=event['start_bar_id'],event['end_bar_id'];kind=event['kind']
        if event['status']=='unknown' or a is None or b is None:
            pending.append({'kind':kind,'reason':event['visual_reason']});continue
        if a not in ids or b not in ids:raise ValueError('model proposed unavailable bar_id:'+str((a,b)))
        span=[ids[a],ids[b]]
        if span[0]>span[1]:raise ValueError('model proposed reversed event range')
        key='tests' if kind=='test' else kind
        if key=='tests':events.setdefault(key,[]).append(span)
        elif key in events:raise ValueError('duplicate non-test event kind:'+key)
        else:events[key]=span
        if event.get('rule_ref'):refs[key]=event['rule_ref']
    result={'source_input_sha256':public['source_input_sha256'],'mode':candidate['mode'],
            'direction':candidate['direction'],'branch':candidate['branch'],'instrument_type':'stock',
            'origin':'local_model_event_proposal_m36_not_GT','level':candidate['key_level'],
            'events':events,'rule_refs':refs}
    return result,pending

def freeze_record(c,ident,record):
    c.execute('CREATE TABLE IF NOT EXISTS research_event_extractions(id TEXT PRIMARY KEY,record_json TEXT NOT NULL,record_sha256 TEXT NOT NULL)')
    c.execute('INSERT INTO research_event_extractions VALUES(?,?,?)',(ident,json.dumps(record,ensure_ascii=False),digest(record)))
