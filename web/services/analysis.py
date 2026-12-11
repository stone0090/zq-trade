"""分析服务层 - 封装 core/ 分析引擎"""
import logging
import sys
import json
import threading
import tempfile
import os
import uuid
import hashlib
import math
from copy import deepcopy
from pathlib import Path
from datetime import datetime

# 确保项目根目录在路径中
_root = Path(__file__).resolve().parent.parent.parent
if str(_root) not in sys.path:
    sys.path.insert(0, str(_root))

from core import fetch_kline, detect_market, get_stock_name
from core import run_full_analysis, AnalyzerConfig
from core.serializer import scorecard_to_dict, extract_grades
from core.utils.helpers import clean_ohlcv

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

logger = logging.getLogger(__name__)
_chart_lock = threading.Lock()


def get_progress():
    from web.services.analysis_tasks import get_task_manager
    return get_task_manager().progress()


def is_running():
    return get_progress()['running']


def stop_analysis(stock_id=None):
    from web.services.analysis_tasks import get_task_manager
    return get_task_manager().cancel(stock_id)


def analyze_stock(symbol: str, end_date=None, chart_dir=None):
    from web.services.analysis_contract import AnalysisResult, get_backend
    backend = get_backend()
    result = backend.analyze(symbol, end_date, chart_dir)
    result = {**result, 'engine':backend.name}
    return AnalysisResult.model_validate(result).model_dump()


def _checked_frozen_input(evidence, frame, symbol, market, end_date):
    """Preserve source time semantics only when the actual analyzed bars match."""
    import pandas as pd
    dataset = evidence.get('dataset') if isinstance(evidence, dict) else None
    if not isinstance(dataset, dict):
        raise ValueError('冻结输入缺少数据集')
    encoded = json.dumps(dataset, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()
    if hashlib.sha256(encoded).hexdigest() != evidence.get('sha256'):
        raise ValueError('冻结输入来源指纹不符')
    if (dataset.get('symbol'), dataset.get('market'), dataset.get('period')) != (symbol, market, '1h'):
        raise ValueError('冻结输入标的、市场或周期不符')
    bars = dataset.get('bars')
    if not isinstance(bars, list) or len(bars) != len(frame) or not bars:
        raise ValueError('实际分析K线与冻结输入数量不符')
    if not frame.index.is_monotonic_increasing or frame.index.has_duplicates:
        raise ValueError('实际分析K线顺序与冻结输入不符')
    try:
        for source, (timestamp, row) in zip(bars, frame.iterrows()):
            if pd.Timestamp(source['time']) != timestamp:
                raise ValueError('实际分析K线时间与冻结输入不符')
            for key in ('Open', 'High', 'Low', 'Close', 'Volume'):
                expected, actual = float(source[key]), float(row[key])
                if not math.isfinite(expected) or not math.isfinite(actual) or expected != actual:
                    raise ValueError('实际分析K线数值与冻结输入不符，不能沿用原指纹')
        if pd.Timestamp(dataset['cutoff']) != frame.index[-1]:
            raise ValueError('实际分析截止与冻结输入不符')
        if end_date is not None and pd.Timestamp(end_date) != frame.index[-1]:
            raise ValueError('请求截止与冻结输入不符')
    except (KeyError, TypeError, OverflowError) as error:
        raise ValueError('冻结输入K线字段无效') from error
    return deepcopy(evidence)


def _rule_analyze_stock(symbol: str, end_date: str = None, chart_dir: str = None, frame=None, symbol_name=None, *, direction='auto') -> dict:
    """
    分析单只股票，返回完整结果。

    Returns:
        {
            'score_card': dict,
            'grades': {dl_grade, pt_grade, ...},
            'conclusion': str,
            'position_size': str,
            'symbol_name': str,
            'market': str,
            'chart_path': str or None,
        }
    """
    from core.analyzer.scorer import validate_analysis_direction
    validate_analysis_direction(direction)
    market = detect_market(symbol)

    df = fetch_kline(symbol=symbol, end_date=end_date, bars=300) if frame is None else frame.copy()
    if df is None or df.empty:
        raise ValueError(f"未能获取到 {symbol} 的有效数据")
    frozen_input = deepcopy(df.attrs.pop('_zq_frozen_input_evidence', None))
    df = clean_ohlcv(df)
    if frozen_input is not None:
        # Validate before inference/chart generation, including any cleaning.
        frozen_input = _checked_frozen_input(frozen_input, df, symbol, market, end_date)

    config = AnalyzerConfig()
    card = run_full_analysis(df, symbol=symbol, config=config, market=market, direction=direction)
    card.symbol_name = (symbol_name or symbol) if frame is not None else get_stock_name(symbol)
    card.market = market

    # 生成图表
    chart_path = None
    if chart_dir:
        from core.report.chart import _build_chart
        chart_dir_path = Path(chart_dir)
        chart_dir_path.mkdir(parents=True, exist_ok=True)
        filepath = str(chart_dir_path / f"{symbol}_{(end_date or 'latest').replace(':','-').replace(' ','_')}_{uuid.uuid4().hex}.png")

        with _chart_lock:
            fig = _build_chart(df, card)
            temporary = None
            try:
                with tempfile.NamedTemporaryFile(dir=chart_dir_path,suffix='.png',delete=False) as output:
                    temporary = output.name
                fig.savefig(temporary, dpi=150, bbox_inches='tight', facecolor='white')
                os.replace(temporary,filepath)
            finally:
                plt.close(fig)
                if temporary and os.path.exists(temporary):
                    os.unlink(temporary)

        chart_path = filepath

    card_dict = scorecard_to_dict(card)
    previous = df['Close'].shift(1)
    tr = (df['High']-df['Low']).to_frame('range')
    tr['high'] = (df['High']-previous).abs()
    tr['low'] = (df['Low']-previous).abs()
    card_dict['risk_metadata'] = {'atr': float(tr.max(axis=1).tail(14).mean())}
    # Freeze the actual analyzed input with the result. Historical chart/GT
    # evidence must never be reconstructed later from a changing cache.
    dataset = {'schema_version':1,'symbol':symbol,'market':market,
               'period':'1h','bar_time_convention':'provider_hourly_timestamp',
               'cutoff':str(df.index[-1]),
               'bars':[{'id':i,'time':str(timestamp),
                        **{key:float(row[key]) for key in ('Open','High','Low','Close','Volume')}}
                       for i,(timestamp,row) in enumerate(df.iterrows())]}
    encoded = json.dumps(dataset,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()
    card_dict['input_evidence'] = frozen_input if frozen_input is not None else {
        'dataset':dataset,'sha256':hashlib.sha256(encoded).hexdigest()}
    grades = extract_grades(card_dict)

    conclusion = ''
    if card.conclusion_lines:
        conclusion = card.conclusion_lines[0] if card.conclusion_lines else ''

    # 数据最后时间（K线最新时间戳）
    last_data_time = str(df.index[-1])

    return {
        'score_card': card_dict,
        'grades': grades,
        'conclusion': conclusion,
        'position_size': card.position_size or '',
        'symbol_name': card.symbol_name or '',
        'market': market,
        'direction': card.analysis_direction,
        'chart_path': chart_path,
        'last_data_time': last_data_time,
        'last_price': float(df['Close'].iloc[-1]),
        'refresh_failed': bool(df.attrs.get('refresh_failed')),
    }


def analyze_stocks_sync(stock_ids, db_path, chart_dir, reserved=False, wait=False):
    """CLI/test compatibility: run through the same durable task pipeline."""
    from web import config
    from web.services.analysis_tasks import AnalysisTaskManager
    manager = AnalysisTaskManager(db_path,chart_dir,config.LABELED_CASES_CSV,
                                  config.ANALYSIS_QUEUE_LIMIT,analyze=analyze_stock)
    batch = manager.submit(stock_ids, start_worker=False)
    for task_id in batch['task_ids']:
        manager.run_task(task_id)
