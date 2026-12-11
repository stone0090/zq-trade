"""Explicit research event annotations; caller statements never confer quality."""
from typing import Literal
from pydantic import BaseModel,ConfigDict,Field,model_validator
from .geometry import BRANCH_EVENTS
class EventEvidence(BaseModel):
    model_config=ConfigDict(extra='forbid',allow_inf_nan=False)
    source_input_sha256:str=Field(pattern=r'^[0-9a-f]{64}$')
    mode:Literal['standard','intent']
    direction:Literal['long','short']
    branch:str=Field(min_length=1,max_length=80)
    instrument_type:Literal['stock','future','unknown']='unknown'
    origin:str=Field(min_length=1,max_length=500)
    level:list[float]|None=Field(default=None,min_length=2,max_length=2)
    events:dict[str,list]=Field(default_factory=dict,max_length=20)
    rule_refs:dict[str,str]=Field(default_factory=dict,max_length=20)
    release_phase:Literal['1st','2nd','3rd']|None=None
    @model_validator(mode='after')
    def scope(self):
        if (self.mode,self.branch) not in BRANCH_EVENTS:raise ValueError('unsupported annotated mode/branch')
        if self.level is not None and self.level[0]>self.level[1]:raise ValueError('reversed key level')
        return self

def bound_annotation(value,*,mode,direction,branch,source_sha):
    if value is None:return None
    result=EventEvidence.model_validate(value).model_dump(exclude_none=True)
    if (result['mode'],result['direction'],result['branch'],result['source_input_sha256'])!=(mode,direction,branch,source_sha):raise ValueError('事件证据与冻结模式/方向/分支/行情不一致')
    return result
