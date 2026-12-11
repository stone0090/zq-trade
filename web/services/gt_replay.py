"""Reanalyze GT inputs locally at their frozen boundary, never current quotes."""
import hashlib
import json
from copy import deepcopy


def frozen_frame(stock, db_path=None):
    from web.services.gt_inputs import original_evidence, prepared_evidence
    evidence = original_evidence(stock)
    dataset = evidence.get('dataset')
    if not dataset or dataset.get('period') != '1h':
        evidence = prepared_evidence(stock, db_path) or evidence
    return validate_frozen_frame(stock, evidence)


def validate_frozen_frame(stock, evidence):
    import pandas as pd
    dataset = evidence.get('dataset')
    if not isinstance(dataset, dict):
        raise ValueError('缺少冻结行情，请先补齐该样本的历史数据')
    encoded = json.dumps(dataset, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()
    if hashlib.sha256(encoded).hexdigest() != evidence.get('sha256'):
        raise ValueError('冻结行情校验失败，保留原图和结果')
    if dataset.get('symbol') != stock['symbol'] or dataset.get('market') != stock['market']:
        raise ValueError('冻结行情与当前样本不一致')
    if dataset.get('period') != '1h':
        raise ValueError('六维分析需要对应截止时点的1小时历史行情')
    rows = dataset.get('bars')
    if not isinstance(rows, list) or not rows:
        raise ValueError('冻结行情为空')
    frame = pd.DataFrame(rows)
    frame.index = pd.to_datetime(frame.pop('time'))
    required = ['Open', 'High', 'Low', 'Close', 'Volume']
    frame = frame[required].astype(float)
    if not frame.index.is_monotonic_increasing or frame.index.has_duplicates:
        raise ValueError('冻结行情时间顺序无效')
    from web.routes.labels import snapshot_cutoff
    last = str(frame.index[-1])
    if not stock.get('kline_end_time') or snapshot_cutoff(stock['market'], last) != snapshot_cutoff(stock['market'], stock['kline_end_time']):
        raise ValueError('冻结行情末端与GT样本不一致')
    if dataset.get('cutoff') and snapshot_cutoff(stock['market'], last) != snapshot_cutoff(stock['market'], dataset['cutoff']):
        raise ValueError('冻结行情截止声明不一致')
    # Carry the verified source contract through callers that pass only a frame.
    # The analysis service validates it again against the actual cleaned bars.
    frame.attrs['_zq_frozen_input_evidence'] = deepcopy(evidence)
    return frame, evidence


def replay_direction(stock, db_path=None):
    """Recompute the direction from DN, not old results or teacher labels."""
    return 'auto'


def replay_availability(stock, db_path=None):
    """Can the program rerun its saved input? Teacher-GT validity is separate.

    Normal reanalysis determines its side from DN on the saved input. Neither
    a legacy long result nor a teacher's historical question fixes that side.
    """
    if not stock.get('is_gt_sample'):
        return True, None
    try:
        replay_direction(stock, db_path)
        frozen_frame(stock, db_path)
        return True, None
    except (ValueError, KeyError, TypeError, AttributeError, OSError) as error:
        return False, str(error)


def analyze_frozen_sample(stock, chart_dir, db_path=None):
    available, reason = replay_availability(stock, db_path)
    if not available:
        raise ValueError(reason)
    frame, evidence = frozen_frame(stock, db_path)
    from web.services.analysis import _rule_analyze_stock
    result = _rule_analyze_stock(stock['symbol'], str(frame.index[-1]), chart_dir,
                                 frame=frame, symbol_name=stock.get('symbol_name'),
                                 direction=replay_direction(stock, db_path))
    if result['score_card'].get('input_evidence') != evidence:
        raise ValueError('重放结果未保留实际冻结输入，拒绝事后覆盖来源记录')
    result['score_card']['replayed_frozen_input_sha256'] = evidence['sha256']
    # Preserve the source qualification in research records, without making it
    # a prerequisite for running the ordinary program on its saved snapshot.
    result['score_card']['gt_reanalysis_scope'] = 'saved-input-rule-analysis'
    result['engine'] = 'rules'
    return result
