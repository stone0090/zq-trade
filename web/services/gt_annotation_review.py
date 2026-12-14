"""Keep human review drafts and history separate from the GT used for scoring."""
import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor, TimeoutError
from contextlib import closing
from dataclasses import dataclass
from threading import Lock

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


class ReviewConflict(ValueError):
    pass


class EvidencePending(Exception):
    def __init__(self):
        super().__init__('PT 价带核验中，本次未保存，请稍后重试')


@dataclass(eq=False)
class _Attempt:
    key: str


class _EvidencePreparation:
    def __init__(self, timeout=15):
        self.timeout = timeout
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix='gt-pt')
        self.lock = Lock()
        self.active = None
        self.failed = None

    def _finish(self, future):
        missing = not future.cancelled() and future.exception() is None and future.result() is None
        with self.lock:
            if self.active is None or self.active[1] is not future:
                return
            attempt, _ = self.active
            self.active = None
            # Keep only one digest for a retry after all callers timed out.
            if missing:
                self.failed = attempt

    def prepare(self, root, snapshot, rating):
        from web.services import chart_coordinates
        from web.services.gt_rating_display import market_digest

        key = market_digest([str(root), snapshot['sha256'], rating])
        # A bound cache requires a complete frozen dataset. Recheck the
        # saved basis synchronously even when the platform is already bound.
        cached = snapshot.get('dataset') and chart_coordinates.read(
            root, snapshot, rating['prediction'], rating['release'], gt=True)
        if cached and cached.get('pt'):
            with self.lock:
                if self.failed and self.failed.key == key:
                    self.failed = None
            return chart_coordinates.prepare_gt(root, snapshot, rating)

        with self.lock:
            if self.failed and self.failed.key == key:
                self.failed = None
                return None
            start = self.active is None
            if start:
                future = self.pool.submit(chart_coordinates.prepare_gt, root, snapshot, rating)
                attempt = _Attempt(key)
                self.active = attempt, future
            else:
                attempt, future = self.active
                if attempt.key != key or future.done():
                    raise EvidencePending()

        # Registration can invoke the callback immediately. Never hold the
        # slot lock here or while waiting for another caller's preparation.
        if start:
            future.add_done_callback(self._finish)
        try:
            marks = future.result(timeout=self.timeout)
        except TimeoutError as exc:
            raise EvidencePending() from exc
        # The waiter can wake before the completion callback has run.
        self._finish(future)
        if marks is None:
            with self.lock:
                if self.failed is attempt:
                    self.failed = None
        return marks


_evidence = _EvidencePreparation()


@dataclass
class Comparison:
    entry: dict | None
    grades: dict
    verified_entry: dict | None = None
    digest: str | None = None
    platform: list | None = None


def same_entry(submitted, expected):
    return submitted == expected and (
        expected is None or all(type(submitted[k]) is type(v) for k, v in expected.items())
    )


def _binding(conn, stock_id):
    from core.rating_engine.config import RELEASE_SHA
    from web.services.gt_rating import active_view_release
    from web.services.gt_rating_display import entry_context, market_digest
    from web.services.gt_rule_versions import snapshot_from_connection

    if active_view_release(conn) != RELEASE_SHA:
        raise ReviewConflict('系统评级版本已变化，请刷新后重新核对')
    snapshot = snapshot_from_connection(conn, stock_id)
    ds = snapshot['dataset']
    if ds['period'] != '1h' or market_digest(ds) != snapshot['sha256']:
        raise ReviewConflict('冻结小时行情已变化，请刷新后重新核对')
    source = (snapshot.get('historical_source') or {}).get('original_frozen_sha256') or snapshot['sha256']
    row = conn.execute("""
        SELECT result_json FROM gt_current_ratings
        WHERE stock_id=? AND release=? AND input_sha=? AND source_sha=? AND cutoff=?
    """, (stock_id, RELEASE_SHA, snapshot['sha256'], source, ds['cutoff'])).fetchone()
    if not row:
        raise ReviewConflict('当前冻结行情缺少同版本系统评级，请刷新后重新核对')
    rating = json.loads(row[0])
    if rating['release'] != RELEASE_SHA:
        raise ReviewConflict('系统评级版本已变化，请刷新后重新核对')
    if rating.get('input_sha', snapshot['sha256']) != snapshot['sha256']:
        raise ReviewConflict('系统评级与冻结行情不一致，请刷新后重新核对')
    pred = rating['prediction']
    if rating.get('score_card', {}).get('analysis_direction', pred['direction']) != pred['direction']:
        raise ReviewConflict('系统评估方向不一致，请刷新后重新核对')
    entry = dict(entry_context(snapshot, pred), release=RELEASE_SHA)
    if rating['record'] != entry['entry_sha']:
        raise ReviewConflict('系统评估入口已变化，请刷新后重新核对')
    grades = rating['grades']
    if set(grades) != set(DIMENSIONS) or pred['grades'] != {
            field.removesuffix('_grade'): value for field, value in grades.items()}:
        raise ReviewConflict('系统评级与预测不一致，请刷新后重新核对')
    market_digest(rating)  # Reject non-finite values anywhere in the evidence.
    return snapshot, rating, entry


def _load(stock_id, conn=None):
    from web import config

    try:
        if conn is not None:
            return _binding(conn, stock_id)
        with closing(sqlite3.connect(config.DB_PATH.resolve().as_uri() + '?mode=ro', uri=True)) as db:
            db.row_factory = sqlite3.Row
            db.execute('BEGIN')
            return _binding(db, stock_id)
    except ReviewConflict:
        raise
    except (LookupError, ValueError, TypeError, AttributeError, OverflowError) as exc:
        raise ReviewConflict('冻结行情或系统评估入口无效，请刷新后重新核对') from exc


def saved_system_entry(stock_id):
    try:
        return _load(stock_id)[2]
    except ReviewConflict:
        return None


def saved_system_grades(stock_id, *, comparison=None, conn=None):
    """Prepare outside the lock, then revalidate using the writer's own snapshot."""
    from web import config
    from web.services import chart_coordinates
    from web.services.gt_rating_display import market_digest

    try:
        snapshot, rating, entry = _load(stock_id, conn)
        grades = rating['grades']
        if not comparable(grades):
            raise ReviewConflict('系统六维尚不可完整比较')
        pred = rating['prediction']
        if comparison is not None:
            if not same_entry(comparison.entry, entry):
                raise ReviewConflict('系统评估入口或版本已变化，请刷新后重新核对')
            if comparison.grades != grades:
                raise ReviewConflict('系统评级已变化，请刷新后重新核对')
            digest = market_digest([entry, rating])
            if conn is None:
                comparison.digest = digest
            elif comparison.digest != digest:
                raise ReviewConflict('系统预测已变化，请刷新后重新核对')
            else:
                comparison.verified_entry = entry

        if grades['pt_grade'] in ('S', 'A', 'B'):
            preparing = comparison is not None and conn is None
            if preparing:
                marks = _evidence.prepare(config.CHARTS_DIR, snapshot, rating)
            else:
                marks = chart_coordinates.read(config.CHARTS_DIR, snapshot, pred, rating['release'], gt=True)
            pt = chart_coordinates.sanitize(marks or {}, pred).get('pt')
            if not pt or (comparison is not None and not preparing and pt != comparison.platform):
                raise ReviewConflict('缺少可核验的同版 PT 价带证据，请补充 PT 证据后重试')
            if preparing:
                comparison.platform = pt
        return grades
    except ReviewConflict:
        if comparison is not None:
            raise
        return None
