"""Bounded, source-linked research commands. No caller-provided decision authority."""
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator, field_validator
from core.intent.profiles import ProfileRange,TradeImportMetadata

class Strict(BaseModel):
    model_config = ConfigDict(extra='forbid', allow_inf_nan=False)

class CreateCase(Strict):
    key: str = Field(min_length=1, max_length=128)
    origin_kind: Literal['instrument', 'annotation', 'opportunity']
    origin_id: str = Field(min_length=1, max_length=128)
    expected_input_sha256: str = Field(min_length=64, max_length=64)
    cutoff: str | None = None
    direction: Literal['long', 'short']
    location_branch: Literal['key_level', 'concentration']
    entry_form: Literal['breakout', 'retest_ty', 'retest_reaction', 'poc_lean']
    concentration_method: Literal['price_visual', 'experienced_visual'] = 'price_visual'
    purpose: Literal['development', 'teaching'] = 'development'
    experience_scope: Literal['regular', 'experienced'] = 'regular'

    @model_validator(mode='after')
    def branch(self):
        if self.entry_form == 'poc_lean' and self.location_branch != 'concentration':
            raise ValueError('POC依托仅用于集中区域')
        if self.entry_form.startswith('retest') and self.location_branch != 'key_level':
            raise ValueError('当前回踩路径仅用于关键位置')
        if self.concentration_method == 'experienced_visual' and self.experience_scope != 'experienced':
            raise ValueError('视觉经验路径需明确经验范围')
        return self

class BoundCommand(Strict):
    expected_revision: int = Field(ge=0)
    input_sha256: str = Field(min_length=64, max_length=64)

class Event(BoundCommand):
    kind: Literal['structure','location','concentration','test','breakout','run','return','ty','startup','reaction','lean']
    start_bar: int = Field(strict=True, ge=0)
    end_bar: int = Field(strict=True, ge=0)
    price_low: float | None = None
    price_high: float | None = None
    note: str = Field(min_length=1,max_length=2000)
    replaces_id: str | None = None

    @model_validator(mode='after')
    def bounds(self):
        if self.start_bar > self.end_bar: raise ValueError('起点不能晚于终点')
        if (self.price_low is None) != (self.price_high is None): raise ValueError('价格边界需成对填写')
        if self.price_low is not None and self.price_low > self.price_high: raise ValueError('价格下沿不能高于上沿')
        return self

class CriterionReview(Strict):
    criterion: str = Field(min_length=1,max_length=80)
    state: Literal['pass','fail','unknown','not_yet']
    event_refs: list[str] = Field(default_factory=list,max_length=100)
    reason: str = Field(min_length=1,max_length=2000)
    source_rule: str = Field(min_length=1,max_length=100)
    @field_validator('reason')
    @classmethod
    def nonblank(cls,v):
        if not v.strip(): raise ValueError('审核理由不能为空')
        return v.strip()

class TimingReview(Strict):
    state: Literal['pass','fail','unknown']
    evidence_available_at: str
    decision_at: str
    source: str = Field(min_length=1,max_length=2000)
    reason: str = Field(min_length=1,max_length=2000)

class Review(BoundCommand):
    action: Literal['review','withdraw'] = 'review'
    withdraw_reason: str = Field(default='',max_length=2000)
    timing: TimingReview | None = None
    reviewer: str = Field(min_length=1,max_length=100)
    criteria: list[CriterionReview] = Field(default_factory=list,max_length=30)
    @field_validator('reviewer')
    @classmethod
    def nonblank(cls,v):
        if not v.strip(): raise ValueError('审核者不能为空')
        return v.strip()

class Evaluate(BoundCommand):
    save_watch: bool = False

class Proposal(BoundCommand):
    model: str = Field(min_length=1,max_length=200)
    observations: str = Field(min_length=1,max_length=8000)

class BarProfileCommand(BoundCommand):
    kind: Literal['estimated_profile','price_occupancy']
    start_bar: int = Field(strict=True,ge=0)
    end_bar: int = Field(strict=True,ge=0)
    bin_anchor: str = Field(min_length=1,max_length=64)
    bin_width: str = Field(min_length=1,max_length=64)

    @model_validator(mode='after')
    def profile_bounds(self):
        if self.start_bar > self.end_bar:raise ValueError('起点不能晚于终点')
        return self

class ProfileSampleCommand(Strict):
    range: ProfileRange
    data_kind: Literal['trade_price_volume','time_tpo']
    period_seconds: int = Field(default=1800,strict=True,ge=1,le=86400)

class StockTradeImport(BoundCommand):
    raw_csv: str = Field(min_length=1,max_length=20_000_000)
    metadata: TradeImportMetadata
    range: ProfileRange
    imported_by: str = Field(min_length=1,max_length=100)

class ProfileEvidence(BoundCommand):
    profile_id: str = Field(min_length=1,max_length=100)
    aspect: Literal['source','coverage','units','timezone','granularity','sequence','adjustment','quality']
    reference: str = Field(min_length=1,max_length=2000)
    content: str = Field(min_length=1,max_length=100_000)
    submitted_by: str = Field(min_length=1,max_length=100)

class ProfileCheck(Strict):
    aspect: Literal['source','coverage','units','timezone','granularity','sequence','adjustment','quality']
    state: Literal['pass','fail','unknown']
    evidence_refs: list[str] = Field(min_length=1,max_length=100)
    reason: str = Field(min_length=1,max_length=2000)

class ProfileAudit(BoundCommand):
    profile_id: str = Field(min_length=1,max_length=100)
    reviewer: str = Field(min_length=1,max_length=100)
    checks: list[ProfileCheck] = Field(min_length=1,max_length=8)

class PriceAnchors(BoundCommand):
    profile_id: str = Field(min_length=1,max_length=100)
    start_bar: int = Field(strict=True,ge=0)
    end_bar: int = Field(strict=True,ge=0)
    high_bar: int = Field(strict=True,ge=0)
    low_bar: int = Field(strict=True,ge=0)
    chart_adjustment: Literal['unknown','unadjusted','qfq','hfq']
    adjustment_evidence_refs: list[str] = Field(max_length=100)
    note: str = Field(min_length=1,max_length=2000)

class IntentCondition(Strict):
    criterion: str
    label: str
    state: Literal['pass','fail','unknown','not_yet']
    reason: str
    source_rule: str

class IntentDecision(Strict):
    strategy_mode: Literal['intent'] = 'intent'
    entry_subtype: str = ''
    technical_status: Literal['ELIGIBLE','WAIT','REVIEW','REJECT'] = 'REVIEW'
    source_authority: str = 'provisional_course_text_manual_research'
    timing_review: dict = Field(default_factory=dict)
    missing_evidence: list[str] = Field(default_factory=list)
    observable_facts: dict = Field(default_factory=dict)
    risk_plan_interface: dict = Field(default_factory=dict)
    policy_version: str
    recognition: Literal['pass','fail','unknown']
    conditions: list[IntentCondition]
    failed: list[str]
    missing: list[str]
    stale_issues: list[str]
    research_watch_eligible: bool
    entry_qualification: Literal['unknown'] = 'unknown'
    entry_missing: list[str]
    trade_alert_eligible: Literal[False] = False
    position_size: None = None
    teacher_gt: Literal[False] = False

    @model_validator(mode='after')
    def watch_scope(self):
        if self.research_watch_eligible and (self.recognition!='pass' or self.stale_issues):
            raise ValueError('失效或未通过的识别不能进入研究关注')
        return self
