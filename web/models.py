"""Pydantic 请求/响应模型"""
from pydantic import BaseModel, Field, field_validator
from typing import Optional, List, Literal
from datetime import date, datetime
import re


# ─── 股票导入 ───

class DatedModel(BaseModel):
    @field_validator('tags',check_fields=False)
    @classmethod
    def unique_tags(cls,values):
        if values is None:
            return None
        clean = list(dict.fromkeys(v.strip() for v in values if v.strip()))
        if len(clean)>100 or any(len(v)>128 for v in clean):
            raise ValueError('标签过多或名称过长')
        return clean

    @field_validator('end_date',check_fields=False)
    @classmethod
    def valid_date(cls,value):
        if value is not None:
            if len(value)==10:
                if date.fromisoformat(value).isoformat()!=value:
                    raise ValueError('截止日期必须使用 YYYY-MM-DD')
            else:
                if not re.fullmatch(r'\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}(:\d{2})?',value):
                    raise ValueError('截止时间必须使用 YYYY-MM-DD HH:MM[:SS]（交易所当地时间）')
                value=datetime.fromisoformat(value).isoformat(sep=' ',timespec='seconds')
        return value


class StockImport(DatedModel):
    symbols: List[str] = Field(min_length=1,max_length=1000)
    end_date: str  # 标注导入必须指定截止日期
    tags: Optional[List[str]] = None  # 标签名列表

    @field_validator('symbols')
    @classmethod
    def valid_symbols(cls,values):
        result = [v.strip().upper() for v in values]
        if not result or any(not re.fullmatch(r'[A-Z0-9.^-]{1,20}',v) for v in result):
            raise ValueError('股票代码格式无效')
        return result


class StockUpdate(DatedModel):
    end_date: Optional[str] = None
    tags: Optional[List[str]] = None


class BatchUpdate(DatedModel):
    stock_ids: List[str]
    end_date: Optional[str] = None
    tags: Optional[List[str]] = None
    tag_mode: Literal["replace", "add"] = "replace"  # "replace" 全量替换 | "add" 追加标签


class ImportResult(BaseModel):
    imported: int
    skipped: int
    stock_ids: List[str]


# ─── 标签 ───

class TagCreate(BaseModel):
    name: str = Field(min_length=1,max_length=128)


class TagResponse(BaseModel):
    id: str
    name: str
    stock_count: int
    created_at: str
    locked_reason: Optional[str] = None


# ─── 分析进度 ───

class AnalysisProgress(BaseModel):
    running: bool
    total: int
    completed: int
    current_symbol: Optional[str] = None
    queued: int = 0
    failed: int = 0
    cancelled: int = 0


# ─── 股票列表项 ───

class GTEvaluation(BaseModel):
    dl_grade: Optional[str] = None
    pt_grade: Optional[str] = None
    lk_grade: Optional[str] = None
    sf_grade: Optional[str] = None
    ty_grade: Optional[str] = None
    dn_grade: Optional[str] = None
    position_size: Optional[str] = None
    conclusion: Optional[str] = None


class StockListItem(BaseModel):
    sample_usage: str = 'research'
    id: str
    symbol: str
    symbol_name: str
    market: str
    end_date: Optional[str]
    status: str
    dl_grade: Optional[str]
    pt_grade: Optional[str]
    lk_grade: Optional[str]
    sf_grade: Optional[str]
    ty_grade: Optional[str]
    dn_grade: Optional[str]
    conclusion: Optional[str]
    position_size: Optional[str]
    label_status: str  # "labeled" | "unlabeled"
    review_status: Optional[Literal['doubtful', 'accurate']] = None
    analyzed_at: Optional[str]
    updated_at: Optional[str]
    kline_end_time: Optional[str]
    tags: List[str] = []
    is_gt_sample: bool = False
    sample_purpose: str = 'entry'
    grade_source: str = 'system'
    has_teacher_comparison: bool = False
    system_judgment: Optional[GTEvaluation] = None
    human_gt: Optional[GTEvaluation] = None
    human_review: Optional[GTEvaluation] = None

class StockDetail(BaseModel):
    id: str
    symbol: str
    symbol_name: str
    market: str
    end_date: Optional[str]
    status: str
    analysis_task_id: Optional[str] = None
    monitoring_state: Optional[str] = None
    error_message: Optional[str]
    score_card: Optional[dict]
    decision: Optional[dict] = None
    dl_grade: Optional[str]
    pt_grade: Optional[str]
    lk_grade: Optional[str]
    sf_grade: Optional[str]
    ty_grade: Optional[str]
    dn_grade: Optional[str]
    conclusion: Optional[str]
    position_size: Optional[str]
    label: Optional[dict]
    group_note: str = ""
    analyzed_at: Optional[str]
    updated_at: Optional[str]
    kline_end_time: Optional[str]
    tags: List[str] = []
    fundamentals: Optional[dict] = None
    is_gt_sample: bool = False
    sample_purpose: str = 'entry'
    grade_source: str = 'system'
    label_status: str = 'unlabeled'
    teacher_comparison: Optional[dict] = None
    gt_context_review: Optional[dict] = None
    frozen_replay_available: bool = False
    replay_unavailable_reason: Optional[str] = None
    reanalysis_available: bool = False


# ─── 标注 ───

class LabelUpsert(BaseModel):
    dl_grade: Optional[str] = None
    dl_note: str = ""
    pt_grade: Optional[str] = None
    pt_note: str = ""
    lk_grade: Optional[str] = None
    lk_note: str = ""
    sf_grade: Optional[str] = None
    sf_note: str = ""
    ty_grade: Optional[str] = None
    ty_note: str = ""
    dn_grade: Optional[str] = None
    dn_note: str = ""
    verdict: Optional[str] = None
    reason: str = ""
    group_note: Optional[str] = None

    @field_validator('dl_grade','pt_grade','lk_grade','sf_grade','ty_grade','dn_grade')
    @classmethod
    def valid_grade(cls,value,info):
        allowed = {'1st','2nd','3rd','待定',''} if info.field_name == 'sf_grade' else {'S','A','B','C','待定',''}
        # A completed human review can stop before a downstream grade applies.
        if value is not None and value not in allowed | {'不适用', '未形成', '证据不足'}:
            raise ValueError('不支持的评级')
        return value
