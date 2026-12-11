"""An unannotated image shared by every analysis of the same frozen GT input."""
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from web.services.vision_backend import render_clean_png


GT_CHART_MAX_BARS = 400
GT_CHART_WINDOW_REVISION = f'window-{GT_CHART_MAX_BARS}-v1'


def chart_window(dataset, entry_bar=None):
    """Keep the latest candles and retain the evaluated candle for historical entries."""
    end = len(dataset['bars'])
    if entry_bar is not None and entry_bar < end - GT_CHART_MAX_BARS:
        end = entry_bar + 1
    return max(0, end - GT_CHART_MAX_BARS), end


def frozen_chart(snapshot, chart_root, *, limit_gt_window=True):
    directory = Path(chart_root) / 'gt-blind'
    directory.mkdir(parents=True, exist_ok=True)
    data = snapshot['dataset']
    start = chart_window(data)[0] if limit_gt_window else 0
    suffix = '-' + GT_CHART_WINDOW_REVISION if start else ''
    path = directory / (snapshot['sha256'] + suffix + '.png')
    if path.is_file():
        return path
    visible = {**data, 'bars': data['bars'][start:]}
    result = {'market': data['market'], 'score_card': {'input_evidence': {'dataset': visible}}}
    image = render_clean_png(result, data['symbol'])
    with NamedTemporaryFile(dir=directory, delete=False) as output:
        temporary = Path(output.name)
    try:
        temporary.write_bytes(image)
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)
    return path


def annotated_chart_key(snapshot, prediction, release, *, marks=None, show_annotations=True,
                        sf_observation=None, ty_observation=None, main_summary=False):
    import hashlib
    import json

    version = [sf_observation, 8] if sf_observation else [7]
    if ty_observation is not None:
        version = [sf_observation, ty_observation, 9]
    if show_annotations and marks and any(key in marks for key in ('dl_review', 'dl', 'dl_window', 'dl_backup')):
        version.append('dl-window-count-v1')
    if show_annotations and marks and 'dl' in marks:
        version.append('dl-caption-short-v2')
    if show_annotations and marks and prediction['grades']['dl']=='S':
        dl = next((key for key in ('dl_review','dl','dl_window','dl_backup') if key in marks),None)
        if dl and marks[dl][1] - marks[dl][0] + 1 < 90:
            version.append('dl-unqualified-caption-v1')
    if show_annotations:
        version.append('page-grade-summary-v1')
    version.append('tight-layout-v1')
    if not main_summary and len(snapshot['dataset']['bars']) > GT_CHART_MAX_BARS:
        version.append(GT_CHART_WINDOW_REVISION)
    return hashlib.sha256(json.dumps([snapshot['sha256'], release, prediction, marks, show_annotations, *version],
                                    ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def annotated_chart(snapshot, prediction, release, chart_root, *, marks=None, show_annotations=True,
                    sf_observation=None, ty_observation=None, main_summary=False):
    """Draw bound evaluation coordinates on the current frozen market."""
    from web.services.gt_rating_display import entry, ty_tail

    ds = snapshot['dataset']
    bar = entry(ds, prediction)
    if ty_observation is not None:
        ty_tail(ds, ty_observation)
    if show_annotations:
        from web.services.chart_coordinates import merge
        marks = merge(chart_root, snapshot, prediction, release, marks, gt=not main_summary)
    key = annotated_chart_key(snapshot, prediction, release, marks=marks,
                              show_annotations=show_annotations, sf_observation=sf_observation,
                              ty_observation=ty_observation, main_summary=main_summary)
    directory = Path(chart_root) / 'gt-rating'
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / (key + '.png')
    if path.is_file():
        return path

    import pandas as pd
    import matplotlib.pyplot as plt
    from core.report.chart import _build_chart, _FONT
    from core.types import ScoreCard
    from web.services.analysis import _chart_lock

    start, end = (0, len(ds['bars'])) if main_summary else chart_window(ds, prediction['bar'])
    frame = pd.DataFrame(ds['bars'][start:end]).set_index('time')
    frame.index = pd.to_datetime(frame.index)
    card = ScoreCard(symbol=ds['symbol'], market=ds['market'],
                     data_start=frame.index[0], data_end=frame.index[-1])
    at = prediction['bar'] - start
    final = len(frame) - 1
    color = '#1d4ed8'
    side = '做多' if prediction['direction'] == 'long' else '做空'
    label = f"系统评估 K{prediction['bar']+1} · {side} · {bar['time']} · 收 {bar['Close']:g}"
    with _chart_lock:
        if path.is_file():
            return path
        fig = _build_chart(frame, card, show_summary=False)
        temporary = None
        try:
            ax, _ = fig.axes
            if show_annotations:
                limits = ax.get_ylim()
                ax.set_ylim(limits)
                if final > at:
                    ax.axvspan(at + 0.5, final + 0.5, color='#64748b', alpha=.08)
                    ax.axvline(final, color='#64748b', linewidth=1.5, linestyle=':')
                    ax.text(final, .02, f'冻结截止 K{end}  ',
                            transform=ax.get_xaxis_transform(), ha='right', va='bottom',
                            fontproperties=_FONT, fontsize=19, color='#475569')
                grades = prediction['grades'].copy()
                overlays = dict(marks or {})
                if ty_observation is not None:
                    grades['ty'] = ty_observation['ty']
                    if ty_observation['span'] is None:
                        overlays.pop('ty', None)
                    else:
                        overlays['ty'] = ty_observation['span']
                _draw_dimension_overlays(ax, frame, overlays, grades, _FONT, bar_offset=start)
                ax.axvline(at, color=color, linewidth=1.6, linestyle='--', zorder=7)
                ax.scatter([at], [bar['Close']], color=color, edgecolor='white', s=85, zorder=9)
                ax.annotate(label, xy=(at, .98), xycoords=ax.get_xaxis_transform(),
                            xytext=(-8 if at>len(frame)/2 else 8, 0), textcoords='offset points',
                            ha='right' if at>len(frame)/2 else 'left', va='top',
                            fontproperties=_FONT, fontsize=23, color=color,
                            bbox={'facecolor':'white','edgecolor':color,'pad':4}, zorder=10)
            with NamedTemporaryFile(dir=directory, suffix='.png', delete=False) as output:
                temporary = Path(output.name)
            fig.savefig(temporary, dpi=120, bbox_inches='tight', pad_inches=.10)
            os.replace(temporary, path)
        finally:
            plt.close(fig)
            if temporary is not None:
                temporary.unlink(missing_ok=True)
    return path


def _draw_dimension_overlays(ax, frame, marks, grades, font, *, bar_offset=0):
    from matplotlib.patches import Rectangle

    colors = {'dl':'#047857', 'pt':'#a65305', 'ty':'#0e7490', 'dn':'#6d28d9'}
    bottom, top = ax.get_ylim()
    height = top - bottom

    def caption(dim, detail, x, y, *, above=True, title=None):
        title = title or f'{dim.upper()} {grades[dim]}'
        ax.annotate(f'{title} · {detail}', (x, y),
                    xytext=(0, 7 if above else -7), textcoords='offset points',
                    ha='center', va='bottom' if above else 'top',
                    fontproperties=font, fontsize=21, color=colors[dim],
                    bbox={'facecolor':'white','edgecolor':colors[dim],'alpha':.95,'pad':3},
                    zorder=8)

    original_marks = marks
    last = bar_offset + len(frame) - 1
    marks = {
        name: (max(left, bar_offset) - bar_offset, min(right, last) - bar_offset, *values)
        for name, (left, right, *values) in original_marks.items()
        if right >= bar_offset and left <= last
    }

    def extent(dim):
        left, right = marks[dim][:2]
        rows = frame.iloc[left:right+1]
        return left, right, float(rows.Low.min()), float(rows.High.max())

    def bracket(dim, left, right, y):
        color = colors[dim]
        ax.hlines(y, left, right, color=color, linewidth=2.7, zorder=6)
        ax.vlines([left,right], y-.009*height, y+.009*height,
                  color=color, linewidth=2.1, zorder=6)

    dl = next((name for name in ('dl_review','dl','dl_window','dl_backup') if name in marks),None)
    if dl:
        left, right, low, _ = extent(dl)
        y = max(bottom + .10*height, low - .045*height)
        bracket('dl', left, right, y)
        original_left, original_right = original_marks[dl][:2]
        count = original_right - original_left + 1
        detail = f'{count} 根（K{original_left+1}–K{original_right+1}）'
        if right - left + 1 < count:
            detail += ' · 部分可见'
        title = None
        if grades['dl'] == 'S' and count < 90:
            title = 'DL 候选段'
        elif dl == 'dl_review':
            title = 'DL 复核段'
        elif dl in ('dl_window','dl_backup'):
            title = 'DL 候选段'
        caption('dl', detail, (left+right)/2, y, above=False, title=title)

    if 'pt' in marks:
        left, right, low, high = marks['pt']
        ax.fill_between([left,right], low, high, color=colors['pt'], alpha=.16, zorder=1)
        ax.hlines([low,high], left, right, color=colors['pt'], alpha=.75,
                  linewidth=1.5, zorder=5)
        caption('pt', f'价带 {low:.6g}–{high:.6g}', (left+right)/2, high,
                above=high < top-.12*height)

    for dim in ('ty', 'dn'):
        if dim not in marks:
            continue
        left, right, low, high = extent(dim)
        pad = .013*height
        box = Rectangle((left-.4, low-pad), right-left+.8, high-low+2*pad,
                        facecolor=colors[dim], edgecolor='none', alpha=.14, zorder=3)
        edge = Rectangle((left-.4, low-pad), right-left+.8, high-low+2*pad,
                         fill=False, edgecolor=colors[dim], linewidth=2.0, zorder=6)
        ax.add_patch(box)
        ax.add_patch(edge)
