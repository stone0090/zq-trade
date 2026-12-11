"""Bound the pre-launch chart and locate a contrast between its two scales."""

from io import BytesIO


def closing_position(bars, direction):
    low = min(row['Low'] for row in bars)
    high = max(row['High'] for row in bars)
    if high <= low:
        return None
    close = bars[-1]['Close']
    distance = close - low if direction == 'long' else high - close
    return round(distance / (high - low), 6)


def elevated_context(bars, direction, scope):
    if direction not in ('long', 'short') or not scope:
        return None
    start, end = scope
    if not 0 < start < end < len(bars) - 1 or start < end - start + 1:
        return None
    wider = closing_position(bars[:end+1], direction)
    local = closing_position(bars[start:end+1], direction)
    # A routing condition for the visual review, independent of the LK grade.
    if wider is None or local is None or not local < .75 <= wider:
        return None
    return {'span': [start, end], 'cutoff': bars[end]['time'], 'direction': direction,
            'history_first': bars[0]['time'], 'history_count': end + 1,
            'wide_close_position': wider, 'local_close_position': local}


def context_chart(bars, scope):
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure

    start, end = scope
    figure = Figure(figsize=(11.8, 6.2), layout='constrained')
    FigureCanvasAgg(figure)
    top, bottom = figure.subplots(2, 1)
    top.plot(range(end + 1), [row['Close'] for row in bars[:end+1]], color='#354d66', linewidth=1)
    top.axvspan(start, end, color='#7451a6', alpha=.18)
    top.set_xticks([0, start, end])
    for row in bars[start:end+1]:
        bar = row['id']
        color = '#16805b' if row['Close'] >= row['Open'] else '#bd4050'
        bottom.vlines(bar, row['Low'], row['High'], color=color, linewidth=.8)
        bottom.vlines(bar, row['Open'], row['Close'], color=color, linewidth=2.3)
    bottom.set_xlim(start - .6, end + .6)
    bottom.set_xticks([*range(start, end, 15), end])
    for axis in (top, bottom):
        axis.grid(axis='y', alpha=.2)
    image = BytesIO()
    figure.savefig(image, format='png', dpi=110)
    return image.getvalue()
