"""Read-only comparisons of independently recorded GT annotations.

Missing values are never agreement evidence. Rates describe agreement, not an
adjudication of which annotator is correct.
"""
import json
from collections import Counter, defaultdict

from web.services.gt_query import DIMENSIONS
from web.services.gt_rating import RELEASE_SHA

DIM_KEYS = ('dl', 'pt', 'lk', 'sf', 'ty', 'dn')
PAIRS = ('system_vs_human', 'system_vs_ai', 'ai_vs_human')
SCOPES = ('library', 'train', 'val', 'test', 'all')
MARKETS = ('', 'cn', 'hk', 'us')


def clean(value):
    return '' if value is None else str(value).strip()


def grades(value):
    value = value if isinstance(value, dict) else {}
    return {dim: clean(value.get(column)) for dim, column in zip(DIM_KEYS, DIMENSIONS)}


def is_complete(value):
    return all(value.get(dim) for dim in DIM_KEYS)


def filled_count(value):
    return sum(bool(value.get(dim)) for dim in DIM_KEYS)


def rate_obj(matched, total):
    return dict(matched=matched, total=total, rate=round(100.0 * matched / total, 1) if total else None)


def _load(conn, scope, market):
    samples = []
    if scope in ('library', 'train', 'val', 'all'):
        fields = ', '.join(f'l.{column} AS ai_{column}' for column in DIMENSIONS)
        rows = conn.execute(f"""
            SELECT s.*, {fields}, r.human_json, t.status AS review_status
            FROM gt_rating_library s
            LEFT JOIN labels l ON l.stock_id = s.id
            LEFT JOIN gt_annotation_reviews r
              ON r.id = (SELECT MAX(h.id) FROM gt_annotation_reviews h WHERE h.stock_id = s.id)
              AND r.status != 'resolved'
            LEFT JOIN gt_annotation_review_tags t ON t.stock_id = s.id
            WHERE s.is_gt_sample = 1
        """).fetchall()
        tags = defaultdict(list)
        # A subquery avoids SQLite parameter limits for large libraries.
        for tag in conn.execute("""
            SELECT st.stock_id, tg.name FROM stock_tags st JOIN tags tg ON tg.id = st.tag_id
            WHERE st.stock_id IN (SELECT id FROM gt_rating_library WHERE is_gt_sample = 1)
            ORDER BY tg.name
        """):
            tags[tag['stock_id']].append(tag['name'])
        for raw in rows:
            row = dict(raw)
            sample_tags = tags[row['id']]
            if scope in ('train', 'val') and {'train': '训练集', 'val': '验证集'}[scope] not in sample_tags:
                continue
            try:
                human = json.loads(row['human_json'] or '{}')
            except (ValueError, TypeError):
                human = {}
            human = human if isinstance(human, dict) else {}
            conclusion = clean(row.get('conclusion'))
            samples.append(dict(
                id=row['id'], symbol=clean(row.get('symbol')), symbol_name=clean(row.get('symbol_name')),
                market=clean(row.get('market')), cutoff=clean(row.get('kline_end_time')) or clean(row.get('end_date')),
                direction='long' if '做多' in conclusion else 'short' if '做空' in conclusion else 'unknown',
                tags=sample_tags, review_status=row['review_status'], sample_usage='library',
                detail_url=f"/stocks/{row['id']}", system=grades(row),
                ai=grades({column: row['ai_' + column] for column in DIMENSIONS}),
                human=grades(human), human_reason=clean(human.get('reason')),
            ))
    if scope in ('test', 'all'):
        from web.routes.gt_holdout import library_rows
        try:
            rows = library_rows()
        except OSError:
            rows = []
        for row in rows:
            human = row.get('human_review')
            human = human if isinstance(human, dict) else {}
            samples.append(dict(
                id=row['id'], symbol=clean(row.get('symbol')), symbol_name=clean(row.get('symbol_name')),
                market=clean(row.get('market')), cutoff=clean(row.get('kline_end_time') or row.get('end_date')),
                direction='unknown', tags=list(row.get('tags') or ['测试集']),
                review_status=row.get('review_status'), sample_usage='test', detail_url=row.get('testDetail') or '',
                system=grades(row.get('system_judgment')), ai=grades(row.get('human_gt')),
                human=grades(human), human_reason=clean(human.get('reason')),
            ))
    return [sample for sample in samples if not market or sample['market'] == market]


def _common(sample, left, right):
    return [d for d in DIM_KEYS if sample[left][d] and sample[right][d]]


def _pair_stats(samples, pair, only_complete_human):
    left, right = pair.split('_vs_')
    full = [s for s in samples if is_complete(s[left]) and is_complete(s[right])]
    eligible = [s for s in samples if not (only_complete_human and 'human' in (left, right)) or is_complete(s['human'])]
    comparable = [(s, _common(s, left, right)) for s in eligible]
    comparable = [(s, common) for s, common in comparable if common]
    dimensions, first, buckets = [], Counter(), Counter()
    for s, common in comparable:
        differing = [d for d in common if s[left][d] != s[right][d]]
        if differing:
            d = differing[0]
            first[d] += 1
            buckets[(d, s[left][d], s[right][d])] += 1
    for d in DIM_KEYS:
        values = [(s[left][d], s[right][d]) for s, common in comparable if d in common]
        patterns = Counter((lv, rv) for lv, rv in values if lv != rv)
        matched = sum(lv == rv for lv, rv in values)
        dimensions.append(dict(dim=d, label=d.upper(), **rate_obj(matched, len(values)),
                               diff_count=len(values) - matched,
                               top_patterns=[dict(left=lv, right=rv, count=n) for (lv, rv), n in
                                             sorted(patterns.items(), key=lambda x: (-x[1], x[0]))[:5]]))
    top = [dict(bucket=f'{d.upper()}: {lv} vs {rv}', dim=d, left=lv, right=rv, count=n)
           for (d, lv, rv), n in buckets.items()]
    return dict(
        exact_full=rate_obj(sum(s[left] == s[right] for s in full), len(full)),
        filled_all_match=rate_obj(sum(all(s[left][d] == s[right][d] for d in common) for s, common in comparable), len(comparable)),
        dim_overall=rate_obj(sum(d['matched'] for d in dimensions), sum(d['total'] for d in dimensions)),
        by_dimension=dimensions, first_diff_by_dim=[dict(dim=d, label=d.upper(), count=first[d]) for d in DIM_KEYS],
        top_diff_buckets=sorted(top, key=lambda b: (-b['count'], b['bucket']))[:12],
    )


def evaluate_gt(conn, *, scope='library', market='', pair='system_vs_human', dim='',
                only_diff=True, only_complete_human=False, search=''):
    for name, value, allowed in (('scope', scope, SCOPES), ('market', market, MARKETS),
                                 ('pair', pair, PAIRS), ('dim', dim, ('', *DIM_KEYS))):
        if value not in allowed:
            raise ValueError(f'Invalid {name}: {value}')
    records = _load(conn, scope, market)
    coverage = dict(total_samples=len(records))
    for source in ('system', 'ai', 'human'):
        coverage[source + '_complete'] = sum(is_complete(s[source]) for s in records)
    coverage.update(
        human_partial=sum(0 < filled_count(s['human']) < 6 for s in records),
        human_note_only=sum(filled_count(s['human']) == 0 and bool(s['human_reason']) for s in records),
        human_empty=sum(filled_count(s['human']) == 0 and not s['human_reason'] for s in records),
        review_accurate=sum(s['review_status'] == 'accurate' for s in records),
        review_doubtful=sum(s['review_status'] == 'doubtful' for s in records),
    )
    three_way = dict.fromkeys(('all_agree', 'sys_eq_ai_ne_human', 'ai_eq_human_ne_sys',
                               'sys_eq_human_ne_ai', 'all_differ', 'total'), 0)
    for s in records:
        if not all(is_complete(s[source]) for source in ('system', 'ai', 'human')):
            continue
        sys, ai, human = s['system'], s['ai'], s['human']
        key = ('all_agree' if sys == ai == human else 'sys_eq_ai_ne_human' if sys == ai else
               'ai_eq_human_ne_sys' if ai == human else 'sys_eq_human_ne_ai' if sys == human else 'all_differ')
        three_way[key] += 1
        three_way['total'] += 1
    pairs = {p: _pair_stats(records, p, only_complete_human) for p in PAIRS}
    samples = []
    left, right = pair.split('_vs_')
    needle = search.casefold()
    for s in records:
        if only_complete_human and 'human' in (left, right) and not is_complete(s['human']):
            continue
        common = _common(s, left, right)
        if not common or (dim and dim not in common):
            continue
        diffs = [dict(dim=d, label=d.upper(), left=s[left][d], right=s[right][d])
                 for d in common if s[left][d] != s[right][d]]
        if only_diff and not any(not dim or diff['dim'] == dim for diff in diffs):
            continue
        if needle and not any(needle in clean(field).casefold() for field in
                              (s['symbol'], s['symbol_name'], s['human_reason'], ' '.join(s['tags']))):
            continue
        samples.append(dict(s, diffs=diffs, first_diff_dim=diffs[0]['dim'] if diffs else '',
                            diff_count=len(diffs), all_six_comparable=len(common) == 6))
    samples.sort(key=lambda s: s['symbol'])
    samples.sort(key=lambda s: s['cutoff'], reverse=True)
    samples.sort(key=lambda s: (not bool(s['diff_count']), DIM_KEYS.index(s['first_diff_dim']) if s['first_diff_dim'] else 6))
    return dict(release=RELEASE_SHA[:12], release_full=RELEASE_SHA,
                filters=dict(scope=scope, market=market, pair=pair, dim=dim, only_diff=only_diff,
                             only_complete_human=only_complete_human, search=search),
                coverage=coverage, three_way=three_way, pairs=pairs, active_pair=pairs[pair],
                samples=samples, samples_total=len(samples))
