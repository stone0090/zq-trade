"""Keep human review drafts and history separate from the GT used for scoring."""
from web.services.gt_query import DIMENSIONS

REVIEW_TAGS = {'doubtful': '结果存疑', 'accurate': '结果准确'}


def migrate(conn):
    conn.execute("""
        CREATE TABLE IF NOT EXISTS gt_annotation_reviews (
            id INTEGER PRIMARY KEY,
            stock_id TEXT NOT NULL REFERENCES stocks(id) ON DELETE CASCADE,
            status TEXT NOT NULL CHECK(status IN ('doubtful', 'accurate', 'resolved')),
            human_json TEXT,
            cutoff TEXT,
            label_updated_at TEXT,
            note TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL
        )
    """)
    conn.execute("""
        CREATE INDEX IF NOT EXISTS idx_gt_annotation_reviews_stock
            ON gt_annotation_reviews(stock_id, id DESC)
    """)
    conn.execute("DROP VIEW IF EXISTS gt_annotation_review_tags")
    # Older direct confirmations have no human grades. Keep those rows as history.
    filled = ' AND '.join(f"NULLIF(json_extract(r.human_json, '$.{field}'), '') IS NOT NULL"
                          for field in DIMENSIONS)
    conn.execute(f"""
        CREATE VIEW gt_annotation_review_tags AS
        SELECT r.stock_id, r.status
        FROM gt_annotation_reviews r
        JOIN stocks s ON s.id=r.stock_id AND s.is_gt_sample=1
        WHERE r.id=(SELECT MAX(h.id) FROM gt_annotation_reviews h WHERE h.stock_id=r.stock_id)
          AND (r.status='doubtful' OR (
               r.status='accurate' AND r.cutoff IS COALESCE(s.kline_end_time,s.end_date)
               AND CASE WHEN json_valid(r.human_json) THEN ({filled}) ELSE 0 END
          ))
    """)


def complete(label):
    return bool(label) and all(label[field] for field in DIMENSIONS)


def blocked_ai_grades(grades):
    """Return corrections after an explicit stop in a standard AI rating."""
    stopped = {'C', '不适用', '未形成'}
    if grades['dl_grade'] in stopped | {'A', 'B'}:
        downstream = DIMENSIONS[1:]
    elif any(grades[field] in stopped for field in ('pt_grade', 'lk_grade')):
        downstream = DIMENSIONS[3:]
    elif grades['sf_grade'] in stopped | {'3rd'}:
        downstream = DIMENSIONS[4:]
    elif grades['ty_grade'] in stopped:
        downstream = ('dn_grade',)
    else:
        return {}
    return {field: '不适用' for field in downstream if grades[field] != '不适用'}


def comparable(grades):
    if not grades or set(grades) != set(DIMENSIONS):
        return False
    for field in DIMENSIONS:
        allowed = ('1st', '2nd', '3rd') if field == 'sf_grade' else ('S', 'A', 'B', 'C')
        if grades[field] not in (*allowed, '不适用'):
            return False
    return True


def saved_system_grades(stock_id):
    from web import config
    from web.services.chart_coordinates import read
    from web.services.gt_rating import saved
    from web.services.gt_rule_versions import read_snapshot

    try:
        snapshot = read_snapshot(config.DB_PATH, stock_id)
    except (LookupError, ValueError, KeyError, TypeError):
        return None
    rating = saved(config.DB_PATH, stock_id, snapshot['sha256'])
    if not rating:
        return None
    grades = rating['grades']
    if grades['pt_grade'] in ('S', 'A', 'B'):
        marks = read(config.CHARTS_DIR, snapshot, rating['prediction'], rating['release'], gt=True) or {}
        if 'pt' not in marks:
            return None
    return grades


def saved_system_entry(stock_id):
    from web import config
    from web.services.gt_rating import saved
    from web.services.gt_rating_display import entry_context
    from web.services.gt_rule_versions import read_snapshot

    try:
        snapshot = read_snapshot(config.DB_PATH, stock_id)
        rating = saved(config.DB_PATH, stock_id, snapshot['sha256'])
        return entry_context(snapshot, rating['prediction']) if rating else None
    except (LookupError, ValueError, KeyError, TypeError):
        return None
