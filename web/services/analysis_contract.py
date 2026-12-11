"""The application result boundary shared by rule and future image/model analyzers."""
from datetime import datetime
from typing import Optional, Protocol, Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

DIMENSIONS = ('dl_grade', 'pt_grade', 'lk_grade', 'sf_grade', 'ty_grade', 'dn_grade')

class AnalysisResult(BaseModel):
    model_config = ConfigDict(extra='allow')
    schema_version: int = Field(default=1,ge=1)
    engine: str = Field(default='rules',min_length=1,max_length=64)
    score_card: dict
    grades: dict[str, Optional[str]]
    conclusion: str = ''
    position_size: str = ''
    symbol_name: str = ''
    market: str
    chart_path: Optional[str] = None
    last_data_time: str
    last_price: float = Field(gt=0, allow_inf_nan=False)
    refresh_failed: bool = False
    opportunity_key: str = Field(default='',max_length=256)
    direction: Literal['long','short','unknown']
    mode: Literal['standard','intent','unknown'] = 'standard'
    decision: Optional[dict] = None

    @model_validator(mode='before')
    @classmethod
    def declared_direction(cls, value):
        if isinstance(value, dict):
            from core.decision import resolve_analysis_direction
            card = value.get('score_card') or {}
            resolution = card.get('direction_resolution') or {}
            if (value.get('direction') == 'unknown' and card.get('analysis_direction') == 'unknown'
                    and resolution.get('version') == 'observed-DN-direction-v1'
                    and resolution.get('status') == 'not_observed'):
                return value
            direction = resolve_analysis_direction(value)
            if direction not in ('long','short'):
                raise ValueError('分析结果缺少明确且一致的方向，不能默认做多')
            if 'direction' not in value:
                return {**value, 'direction':direction}
        # Missing/invalid direction is a visible backend contract failure.
        # Do not infer it from grades, chart trend or a previous opportunity.
        return value

    @model_validator(mode='after')
    def attach_decision(self):
        from core.decision import decision_for_result, resolve_analysis_direction, STANDARD_ANALYSIS_VERSION
        direction = resolve_analysis_direction(self.model_dump(exclude={'decision'}))
        if direction in ('long','short') and self.score_card.get('analysis_direction') in (None,''):
            # Persist an explicit backend declaration when only the ScoreCard
            # survives later stock/review reads. Never replace a contradiction.
            self.score_card = {**self.score_card,'analysis_direction':direction}
        if self.mode == 'standard':
            self.score_card = {**self.score_card,'analysis_strategy_version':STANDARD_ANALYSIS_VERSION}
        # Backend-supplied decisions cannot bypass the application's alert policy.
        self.decision = decision_for_result(self.model_dump(exclude={'decision'}))
        self.position_size = self.decision['analysis']['recommendation']
        self.score_card = {**self.score_card,'position_size':self.position_size,
                           'position_reason':self.decision['analysis']['reason']}
        self.score_card = {**self.score_card, 'decision':self.decision}
        return self

    @field_validator('grades')
    @classmethod
    def valid_grades(cls, value):
        if set(value) != set(DIMENSIONS):
            raise ValueError('分析结果必须包含六个评级字段')
        for dim, grade in value.items():
            allowed = {'1st','2nd','3rd','待定',None,''} if dim == 'sf_grade' else {'S','A','B','C','待定',None,''}
            if grade not in allowed:
                raise ValueError(f'{dim} 的评级无效')
        return value

    @field_validator('last_data_time')
    @classmethod
    def valid_timestamp(cls, value):
        if datetime.fromisoformat(value).year < 1990:
            raise ValueError('K线数据时间无效')
        return value

    @field_validator('market')
    @classmethod
    def valid_market(cls, value):
        if value not in ('cn','hk','us'):
            raise ValueError('市场无效')
        return value

class AnalysisBackend(Protocol):
    name: str
    def analyze(self, symbol: str, end_date: Optional[str], chart_dir: Optional[str]) -> dict:
        ...

class RuleAnalysisBackend:
    name = 'rules'
    def analyze(self, symbol, end_date=None, chart_dir=None):
        from web.services.analysis import _rule_analyze_stock
        return _rule_analyze_stock(symbol, end_date, chart_dir)

_backend: AnalysisBackend = RuleAnalysisBackend()

def get_backend() -> AnalysisBackend:
    return _backend


def set_backend(backend: AnalysisBackend):
    """Register an analyzer at application setup; never change grading in HTTP routes."""
    global _backend
    _backend = backend
