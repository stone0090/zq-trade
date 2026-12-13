"""Find the first preserved directional crossing in the primary breakout episode."""


def choose(bars, main):
    current, direction, grades = (main[k] for k in ('bar', 'direction', 'grades'))
    if grades['sf'] != '2nd' or current <= 90:
        return None
    sign = 1 if direction == 'long' else -1
    edge_field = 'High' if direction == 'long' else 'Low'
    opens = [sign * r['Open'] for r in bars[:current + 1]]
    closes = [sign * r['Close'] for r in bars[:current + 1]]
    edges = [sign * r[edge_field] for r in bars[:current + 1]]

    def crossing(i):
        edge = max(edges[i - 90:i])
        return edge if opens[i] <= edge < closes[i] and closes[i - 1] <= edge else None

    if crossing(current) is None:
        return None
    for i in range(max(90, current - 100), current):
        edge = crossing(i)
        if edge is not None and min(closes[i:current + 1]) >= edge:
            return dict(bar=i, edge=edge * sign)
    return None
