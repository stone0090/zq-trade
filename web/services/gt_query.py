"""One GT scope, with explicit rating sources for lists and exports."""
DIMENSIONS = ('dl_grade', 'pt_grade', 'lk_grade', 'sf_grade', 'ty_grade', 'dn_grade')


def human_sql(alias='l'):
    fields = (*DIMENSIONS, 'verdict', 'reason')
    return '(' + ' OR '.join(f"NULLIF(TRIM(COALESCE({alias}.{field},'')),'') IS NOT NULL" for field in fields) + ')'


def has_human(label):
    return bool(label and any(str(label[field] or '').strip()
                             for field in (*DIMENSIONS, 'verdict', 'reason')))


def grade_sql(column, rating_source='effective'):
    if column not in DIMENSIONS:
        raise ValueError('评级字段无效')
    if rating_source == 'system':
        value = 's.' + column
    elif rating_source == 'human':
        value = f"NULLIF(l.{column},'')"
    elif rating_source == 'effective':
        value = f"CASE WHEN {human_sql()} THEN NULLIF(l.{column},'') ELSE s.{column} END"
    else:
        raise ValueError('评分筛选来源无效')
    return value


def grade_options(dimension, value):
    quality = {'S': ('S',), 'A': ('S', 'A'), 'B': ('S', 'A', 'B')}
    release = {'1st': ('1st',), '2nd': ('1st', '2nd'), '3rd': ('3rd',)}
    if value in ('C', '待定', '不适用', '未形成', '证据不足'):
        return (value,)
    return (release if dimension == 'sf' else quality).get(value, ())


def filters(*, tag=None, exclude_tag=None, tag_id=None, label_status=None, market=None, status=None,
            search=None, dl=None, pt=None, lk=None, sf=None, ty=None, dn=None,
            rating_source='effective', human_unlabeled=False):
    if rating_source not in ('effective', 'system', 'human'):
        raise ValueError('评分筛选来源无效')
    conditions = ['s.is_gt_sample=1']
    params = []
    from web.services.gt_annotation_review import REVIEW_TAGS

    for name, predicate in ((tag, 'EXISTS'), (exclude_tag, 'NOT EXISTS')):
        if not name:
            continue
        review_status = next((status for status, label in REVIEW_TAGS.items() if label == name), None)
        if review_status:
            conditions.append(f'{predicate} (SELECT 1 FROM gt_annotation_review_tags r WHERE r.stock_id=s.id AND r.status=?)')
            params.append(review_status)
        else:
            conditions.append(f'{predicate} (SELECT 1 FROM stock_tags st JOIN tags t ON t.id=st.tag_id WHERE st.stock_id=s.id AND t.name=?)')
            params.append(name)
    if tag_id:
        conditions.append('EXISTS (SELECT 1 FROM stock_tags st WHERE st.stock_id=s.id AND st.tag_id=?)')
        params.append(tag_id)
    for column, value in (('market', market), ('status', status)):
        if value:
            conditions.append('s.' + column + '=?')
            params.append(value)
    if search:
        conditions.append('(s.symbol LIKE ? OR s.symbol_name LIKE ? OR s.end_date LIKE ? OR s.market LIKE ?)')
        params.extend(['%' + search + '%'] * 4)
    if label_status:
        if label_status not in ('labeled', 'unlabeled'):
            raise ValueError('标注筛选值无效')
        conditions.append(human_sql() if label_status == 'labeled' else 'NOT ' + human_sql())
    if human_unlabeled:
        saved_content = ' OR '.join(
            f"NULLIF(json_extract(r.human_json, '$.{field}'),'') IS NOT NULL"
            for field in (*DIMENSIONS, 'reason')
        )
        conditions.append(f"""NOT EXISTS (
            SELECT 1 FROM gt_annotation_reviews r
            WHERE r.id=(SELECT MAX(h.id) FROM gt_annotation_reviews h WHERE h.stock_id=s.id)
              AND r.status!='resolved'
              AND CASE WHEN json_valid(r.human_json) THEN ({saved_content}) ELSE 0 END
        )""")
    for dimension, value in (('dl', dl), ('pt', pt), ('lk', lk), ('sf', sf), ('ty', ty), ('dn', dn)):
        allowed = grade_options(dimension, value)
        if not allowed:
            continue
        conditions.append('(' + grade_sql(dimension + '_grade', rating_source) + ') IN (' + ','.join('?' for _ in allowed) + ')')
        params.extend(allowed)
    return 'WHERE ' + ' AND '.join(conditions), params
