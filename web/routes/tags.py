"""标签管理 API"""
import uuid
from datetime import datetime
from fastapi import APIRouter, HTTPException

from web.database import get_db
from web.models import TagCreate, TagResponse
from web.services.gt_annotation_review import REVIEW_TAGS
from web.services.gt_holdout import membership

router = APIRouter(prefix="/api/tags", tags=["tags"])

FIXED_GROUPS = {
    'fixed-training': '训练集',
    'fixed-validation': '验证集',
    'fixed-test': '测试集',
}
FIXED_REVIEWS = {f'review-{status}': name for status, name in REVIEW_TAGS.items()}
LOCKED_REASONS = {
    '训练集': '样本分组',
    '验证集': '样本分组',
    '测试集': '由封存批次维护',
    **dict.fromkeys(REVIEW_TAGS.values(), '由人工复核更新'),
}


def require_editable_tag(value: str):
    if value in LOCKED_REASONS or value in FIXED_GROUPS or value in FIXED_REVIEWS:
        raise HTTPException(409, "固定标签不能创建、改名或删除")


@router.get("", response_model=list[TagResponse])
def list_tags(scope: str = "annotations", include_reviews: bool = False, include_fixed: bool = False, include_test: bool = False):
    if scope not in ("annotations", "universe"):
        raise HTTPException(422, "标签范围无效")
    show_fixed = scope == 'annotations' and include_fixed
    show_reviews = scope == 'annotations' and (include_reviews or include_fixed)
    with get_db() as conn:
        rows = conn.execute("""
            SELECT t.id, t.name, t.created_at,
                   COUNT(s.id) as stock_count
            FROM tags t
            LEFT JOIN stock_tags st ON st.tag_id = t.id
            LEFT JOIN stocks s ON s.id = st.stock_id
                AND ((?='annotations' AND s.is_gt_sample=1) OR (?='universe' AND s.is_gt_sample=0 AND s.end_date IS NULL AND s.monitoring_state IS NOT NULL AND s.monitoring_state!='archived'))
            GROUP BY t.id
            ORDER BY t.created_at DESC
        """,(scope,scope)).fetchall()
        counts = {}
        if show_reviews:
            counts = dict(conn.execute('SELECT status, COUNT(*) FROM gt_annotation_review_tags GROUP BY status'))
    test_counts = {}
    if scope == 'annotations' and include_test:
        from collections import Counter
        from web.routes.gt_holdout import library_rows
        test_counts = Counter(tag for row in library_rows() for tag in row['tags'])
        for status, name in REVIEW_TAGS.items():
            if test_counts[name]:
                counts[status] = counts.get(status, 0) + test_counts[name]
    derived_names = {'测试集', *REVIEW_TAGS.values()}
    tags = [
        TagResponse(
            id=row['id'], name=row['name'], stock_count=row['stock_count'] + (test_counts.get(row['name'],0) if row['name'] not in derived_names else 0),
            created_at=row['created_at'], locked_reason=LOCKED_REASONS.get(row['name']),
        )
        for row in rows if not (show_fixed and row['name'] in derived_names)
    ]
    if show_fixed:
        stored_names = {tag.name for tag in tags}
        for tag_id, name in FIXED_GROUPS.items():
            if name not in stored_names:
                count = len(membership()) if name == '测试集' else 0
                tags.append(TagResponse(id=tag_id, name=name, stock_count=count,
                                        created_at='', locked_reason=LOCKED_REASONS[name]))
    tags.extend(
        TagResponse(id=f'review-{status}', name=name, stock_count=counts.get(status, 0),
                    created_at='', locked_reason=LOCKED_REASONS[name])
        for status, name in REVIEW_TAGS.items() if show_reviews and (show_fixed or status in counts)
    )
    return tags


@router.post("", response_model=TagResponse)
def create_tag(req: TagCreate):
    name = req.name.strip()
    if not name:
        raise HTTPException(400, "标签名不能为空")
    require_editable_tag(name)

    with get_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        existing = conn.execute("SELECT id FROM tags WHERE name=?", (name,)).fetchone()
        if existing:
            raise HTTPException(400, "标签名已存在")

        tag_id = str(uuid.uuid4())
        now = datetime.now().isoformat()
        conn.execute(
            "INSERT INTO tags (id, name, created_at) VALUES (?,?,?)",
            (tag_id, name, now)
        )

    return TagResponse(id=tag_id, name=name, stock_count=0, created_at=now)


@router.put("/{tag_id}", response_model=TagResponse)
def rename_tag(tag_id: str, req: TagCreate):
    name = req.name.strip()
    if not name:
        raise HTTPException(400, "标签名不能为空")
    require_editable_tag(tag_id)
    require_editable_tag(name)

    with get_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT * FROM tags WHERE id=?", (tag_id,)).fetchone()
        if not row:
            raise HTTPException(404, "标签不存在")
        require_editable_tag(row['name'])

        # 检查重名
        dup = conn.execute(
            "SELECT id FROM tags WHERE name=? AND id!=?", (name, tag_id)
        ).fetchone()
        if dup:
            raise HTTPException(400, "标签名已存在")

        conn.execute("UPDATE tags SET name=? WHERE id=?", (name, tag_id))

        count = conn.execute("""
            SELECT COUNT(*) as c FROM stock_tags st
            JOIN stocks s ON s.id = st.stock_id
            WHERE st.tag_id=? AND s.end_date IS NOT NULL AND s.end_date != ''
        """, (tag_id,)).fetchone()['c']

    return TagResponse(
        id=tag_id, name=name,
        stock_count=count, created_at=row['created_at']
    )


@router.delete("/{tag_id}")
def delete_tag(tag_id: str):
    require_editable_tag(tag_id)
    with get_db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT name FROM tags WHERE id=?", (tag_id,)).fetchone()
        if not row:
            raise HTTPException(404, "标签不存在")
        require_editable_tag(row['name'])
        conn.execute("UPDATE universe_source_tags SET tag_id=NULL WHERE tag_id=?",(tag_id,))
        # 只删标签和关联，不删股票
        conn.execute("DELETE FROM stock_tags WHERE tag_id=?", (tag_id,))
        conn.execute("DELETE FROM tags WHERE id=?", (tag_id,))
    return {"message": "标签已删除"}
