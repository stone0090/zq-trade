"""Render saved rule annotations from their frozen input, without re-analysis."""
import hashlib
import json
import os
import tempfile
from pathlib import Path


def is_model_input(path):
    path = Path(path)
    return path.name == 'input.png' and path.parent.parent.name == 'scan_evidence'


def restore_card(saved):
    from core.types import (ScoreCard, StructureResult, PlatformResult, ContourResult,
                            ReleaseResult, SqueezeResult, MomentumResult, GradeScore, ReleaseLevel, PassFail)
    types = dict(dl_result=StructureResult, pt_result=PlatformResult, lk_result=ContourResult,
                 sf_result=ReleaseResult, ty_result=SqueezeResult, dn_result=MomentumResult)
    values = {key: value for key, value in saved.items()
              if key in ScoreCard.__dataclass_fields__ and key not in types}
    card = ScoreCard(**values)
    for key, cls in types.items():
        source = saved.get(key)
        if not source:
            continue
        fields = {k: v for k, v in source.items() if k in cls.__dataclass_fields__}
        for grade_key in ('score', 'resistance_score', 'support_score'):
            grade = fields.get(grade_key)
            if grade is None:
                continue
            if grade == '待定':
                fields.pop(grade_key)
                continue
            if key == 'dl_result' and grade == 'FAIL':
                fields[grade_key] = PassFail.FAIL
                continue
            if key == 'sf_result':
                fields[grade_key] = next(level for level in ReleaseLevel if str(level) == grade)
            else:
                fields[grade_key] = GradeScore[grade]
        setattr(card, key, cls(**fields))
    return card


def replay_chart(record, path):
    """Draw the saved version's own annotations on the exact replay input."""
    import pandas as pd
    from web.services.analysis import _chart_lock
    from core.report.chart import _build_chart, _FONT_TITLE
    import matplotlib.pyplot as plt
    from web.services.gt_rule_versions import display_card

    dataset = record['input']['dataset']
    stored = record['result']
    saved = display_card(record)
    if record['version'] == 'V3':
        components = stored.get('components') or {}
        for key in ('dl_result', 'pt_result', 'lk_result', 'ty_result', 'dn_result', 'sf_result'):
            if not components.get(key):
                saved.pop(key, None)
    with _chart_lock:
        if path.is_file():
            return path
        frame = pd.DataFrame(dataset['bars']).set_index('time')
        frame.index = pd.to_datetime(frame.index)
        card = restore_card(saved)
        card.data_start, card.data_end = frame.index[0], frame.index[-1]
        fig = _build_chart(frame, card)
        main = fig.axes[0]
        main.set_title(f"{record['version']} · {main.get_title()}", fontproperties=_FONT_TITLE, pad=10)
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(dir=path.parent, suffix='.png', delete=False) as output:
                temporary = output.name
            fig.savefig(temporary, dpi=110, bbox_inches='tight', facecolor='white')
            os.replace(temporary, path)
        finally:
            plt.close(fig)
            if temporary and os.path.exists(temporary):
                os.unlink(temporary)
    return path


def saved_instrument_chart_input(row):
    """Read the frozen input for a saved instrument chart, including older charts."""
    from web.services.gt_rating_display import entry, market_digest

    card = json.loads(row['score_card_json'] or '{}') or {}
    if not isinstance(card, dict):
        return None
    snapshot = card.get('input_evidence') or {}
    rating = card.get('six_dimension_rating')
    if not snapshot or (not rating and not row['chart_path']):
        return None
    dataset = snapshot['dataset']
    if (snapshot['sha256'] != market_digest(dataset)
            or dataset['symbol'] != row['symbol'] or dataset['market'] != row['market']
            or dataset['cutoff'] != row['kline_end_time'] or not dataset['bars']):
        raise ValueError('已保存图表与当前品种的冻结行情不一致')
    if rating:
        if rating['input_sha'] != snapshot['sha256']:
            raise ValueError('已保存评级与冻结行情不一致')
        entry(dataset, rating['prediction'])
    return snapshot, rating


def instrument_rating_chart(snapshot, rating, chart_dir, *, annotated):
    from web.services.gt_chart import annotated_chart
    from web.services.gt_rating_basis import saved
    from web.services.gt_rating_display import dn_evidence

    marks = None
    if annotated:
        marks = {}
        try:
            marks.update((saved(chart_dir, snapshot, rating) or {}).get('marks') or {})
        except (OSError, ValueError):
            pass
        pt = (rating.get('basis') or {}).get('pt_mark')
        if pt:
            marks.setdefault('pt', pt)
        if rating.get('dn_reason'):
            marks['dn'], _ = dn_evidence(rating['prediction'], rating['ty_observation'], rating['dn_reason'])
    return annotated_chart(snapshot, rating['prediction'], rating['release'], chart_dir,
                           marks=marks, show_annotations=annotated,
                           sf_observation=rating.get('sf_observation'),
                           ty_observation=rating.get('ty_observation'), main_summary=True)


def saved_analysis_chart(row, chart_dir):
    """Only legacy model-input paths need repair; other chart paths remain unchanged."""
    original = Path(row['chart_path'])
    if not is_model_input(original):
        return original
    saved = json.loads(row['score_card_json'] or '{}')
    evidence = saved.get('input_evidence') or {}
    dataset = evidence.get('dataset') or {}
    encoded = json.dumps(dataset, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()
    if hashlib.sha256(encoded).hexdigest() != evidence.get('sha256'):
        raise ValueError('冻结行情校验失败，不能恢复分析标注')
    bars = dataset.get('bars') or []
    if not bars or any(bar.get('id') != i for i, bar in enumerate(bars)):
        raise ValueError('冻结行情缺失或K线编号不完整')
    import pandas as pd
    if dataset.get('symbol') != row['symbol'] or dataset.get('market') != row['market']:
        raise ValueError('冻结行情与当前品种不一致')
    if pd.Timestamp(bars[-1]['time']) != pd.Timestamp(row['kline_end_time']):
        raise ValueError('冻结行情与当前行情时间不一致')
    if not any(saved.get(key) for key in ('dl_result', 'pt_result', 'ty_result', 'dn_result')):
        raise ValueError('没有可恢复的六维标注结果')
    # Key includes the saved scoring result as well as input. No current rules,
    # market downloads, model output or human GT are used to rebuild this image.
    digest = hashlib.sha256(json.dumps(saved, ensure_ascii=False, sort_keys=True,
                                      separators=(',', ':')).encode()).hexdigest()
    directory = Path(chart_dir) / 'display_repairs'
    path = directory / (digest + '.png')
    from web.services.analysis import _chart_lock
    from core.report.chart import _build_chart
    import matplotlib.pyplot as plt
    with _chart_lock:
        if path.is_file():
            return path
        frame = pd.DataFrame(bars).set_index('time')
        frame.index = pd.to_datetime(frame.index)
        card = restore_card(saved)
        card.symbol = row['symbol']
        card.symbol_name = row['symbol_name'] or saved.get('symbol_name') or row['symbol']
        card.market = row['market']
        card.data_start, card.data_end = frame.index[0], frame.index[-1]
        directory.mkdir(parents=True, exist_ok=True)
        fig = _build_chart(frame, card)
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(dir=directory, suffix='.png', delete=False) as output:
                temporary = output.name
            fig.savefig(temporary, dpi=150, bbox_inches='tight', facecolor='white')
            os.replace(temporary, path)
        finally:
            plt.close(fig)
            if temporary and os.path.exists(temporary):
                os.unlink(temporary)
    return path
