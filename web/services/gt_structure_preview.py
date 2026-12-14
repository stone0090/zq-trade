"""Read-only fixed-coordinate diagnostics within the workbench transaction."""
from datetime import datetime
import json
from zoneinfo import ZoneInfo

from core import rating_v2
from web.services import gt_rating, gt_rating_basis, gt_rating_display as display
from web.services import gt_workbench as wb

_ZONES = {'cn': 'Asia/Shanghai', 'hk': 'Asia/Hong_Kong', 'us': 'America/New_York'}


def _verify_input(conn, stock, snapshot):
    ds = snapshot['dataset']
    row = conn.execute('''SELECT symbol, market, kline_end_time, score_card_json
        FROM stocks WHERE id=? AND is_gt_sample=1''', (stock['id'],)).fetchone()
    wb._require(row and all(row[k] == stock[k] for k in ('symbol', 'market', 'kline_end_time')))
    wb._require(ds['symbol'] == stock['symbol'] and ds['market'] == stock['market'])
    wb._require(ds['cutoff'] == stock['kline_end_time'] == ds['bars'][-1]['time'])
    wb._require(ds['period'] == '1h' and ds['timezone'] == _ZONES[ds['market']]
                and ds['bar_time_convention'] == 'exchange_local_bar_end')
    wb._require(display.market_digest(ds) == snapshot['sha256'])
    original = wb.gt_inputs.original_evidence(dict(row))
    if (original.get('dataset') or {}).get('period') != '1h':
        prepared = conn.execute('''SELECT evidence_json FROM gt_analysis_inputs
            WHERE stock_id=? AND cutoff=? AND original_sha256 IS ?''',
            (stock['id'], ds['cutoff'], original.get('sha256'))).fetchone()
        wb._require(prepared)
        original = json.loads(prepared[0], object_pairs_hook=gt_rating._unique_object)
    wb._require(original['sha256'] == wb._source(snapshot))
    if original['sha256'] != snapshot['sha256']:
        # Recheck the legacy close-label conversion against its actual source.
        verified = wb.gt_rule_versions.snapshot_from_connection(conn, stock['id'])
        wb._require(verified['sha256'] == snapshot['sha256'])


def _coordinates(snapshot, result, panel, span):
    saved = gt_rating_basis.saved(wb.config.CHARTS_DIR, snapshot, result)
    sources = [('result.marks', result.get('marks', {}))]
    if saved is not None:
        sources.append(('gt_rating_basis.saved', saved.get('marks', {})))
    marks = {}
    complete = []
    for name, source in sources:
        wb._require(isinstance(source, dict))
        for key, size in (('dl', 2), ('pt', 4), ('ty', 2)):
            if key not in source:
                continue
            value = source[key]
            wb._require(isinstance(value, list) and len(value) == size
                        and all(type(i) is int for i in value[:2]))
            wb._require(key not in marks or marks[key] == value)
            if key == 'pt':
                wb._require(wb._valid_band(value[2:]) and value[2] < value[3])
            if key == 'ty' and span is not None:
                wb._require(value == span)
            marks[key] = value
        if 'dl' in source and 'pt' in source:
            complete.append(name)
    window = marks.get('dl')
    pt = marks.get('pt')
    for coords in (window, pt):
        if coords is not None:
            wb._require(0 <= coords[0] <= coords[1] <= result['prediction']['bar'])
    if window is not None and pt is not None:
        wb._require(complete and window == pt[:2])
    band = pt[2:] if pt is not None else None
    if band is None:
        return window, None, complete
    for obj in (panel, result, result['prediction']):
        other = obj.get('pt_band')
        wb._require(other is None or (wb._valid_band(other) and other == band))
    return window, band, complete


def _bar(raw, zone):
    stamp = datetime.strptime(raw['time'], '%Y-%m-%d %H:%M:%S')
    values = {k.lower(): raw[k] for k in ('Open', 'High', 'Low', 'Close', 'Volume')}
    return dict(values, timestamp=stamp.replace(tzinfo=zone).isoformat())


def _missing(*items):
    return dict(status='insufficient_evidence', reason='缺少证据或证据不一致',
                missing=list(items), rating_status='not_computed')


def preview(conn, stock, snapshot, release):
    """Keep all coordinates zero-based until rendering. Never compute a grade."""
    item = '样本、冻结摘要、来源或交易所小时收线'
    try:
        _verify_input(conn, stock, snapshot)
        ds = snapshot['dataset']
        item = '同一输入、发行和入口的 V1 已存评级'
        raw = wb._saved(conn, stock, snapshot, release)
        if raw is None:
            return _missing(item)
        panel = wb._checked(raw, 'V1', stock, snapshot, [release])
        if panel['grades']['pt'] == '不适用':
            return _missing('V1 PT 不适用')
        row = conn.execute('''SELECT result_json FROM gt_current_ratings
            WHERE stock_id=? AND release=? AND input_sha=?''',
            (stock['id'], release, snapshot['sha256'])).fetchone()
        result = json.loads(row[0], object_pairs_hook=gt_rating._unique_object)
        pred = result['prediction']
        item = 'DL / PT 同窗或坐标标记冲突'
        ty = result.get('ty_observation')
        span = ty.get('span') if isinstance(ty, dict) else None
        window, band, sources = _coordinates(snapshot, result, panel, span)
        missing = []
        if window is None:
            missing.append('DL 父窗')
        if band is None:
            missing.append('PT 候选价带')
        if span is None:
            missing.append('TY 区间/历史截止')
        else:
            item = 'TY 区间与收线、方向或前缀标记冲突'
            wb._require(isinstance(span, list))
            display.ty_tail(ds, ty)
            wb._require(all(ty[k] == pred[k] for k in ('bar', 'direction', 'entry_sha')))
        if missing:
            return _missing(*missing)
        history_end = min(window[1], span[0] - 1)
        if history_end < window[0]:
            return _missing('TY 区间/历史截止（父窗内无预热前历史）')

        item = '入口前缀小时行情或固定坐标'
        zone = ZoneInfo(ds['timezone'])
        bars = [_bar(bar, zone) for bar in ds['bars'][:pred['bar'] + 1]]
        low, high = band
        center = low + (high - low) / 2
        evidence = rating_v2.evaluate_structure(
            sample_id=stock['id'], frozen_input_digest=snapshot['sha256'], timeframe='1h',
            evaluation_close=bars[-1]['timestamp'], direction=pred['direction'], bars=bars,
            parent_window=window, history_end=history_end,
            bands=[dict(name='PT', lower=low, center=center, upper=high)])
        if evidence['status'] == 'insufficient_evidence':
            return _missing(item)
        if evidence['status'] == 'computed':
            json.dumps(evidence, allow_nan=False)
            v1 = dict(wb._binding(stock, snapshot), release=release, entry=panel['entry'],
                      timezone=ds['timezone'], sources=sources, dl=window, pt=window + band,
                      ty_span=span)
            return dict(status='computed', reason='已按 V1 固定坐标实测结构', missing=[],
                        rating_status='not_computed', v1=v1, evidence=evidence,
                        center_source='由价带上下界推导的算术中点，非 V1 原值')
    except wb.INVALID:
        return _missing(item)
    except Exception:
        pass
    return dict(status='failed', reason='结构预览读取或计算失败', missing=[],
                rating_status='not_computed')
