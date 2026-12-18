"""Lưu nội dung gốc (bảng ``contents``). Biến thể theo nền tảng nằm trong ``meta["variants"]``."""
from __future__ import annotations

import json

from omnicast.storage import db

KINDS = ("article", "video", "image", "carousel")
STATUSES = ("generating", "ready", "failed", "archived")


def _row(row) -> dict:
    data = dict(row)
    data["meta"] = json.loads(data.pop("meta_json") or "{}")
    return data


def get(content_id: int) -> dict:
    with db.connect() as conn:
        row = conn.execute("SELECT c.*, b.name AS brand_name FROM contents c JOIN brands b ON b.id = c.brand_id"
                           " WHERE c.id = ?", (content_id,)).fetchone()
    if not row: raise LookupError("Không tìm thấy nội dung")
    return _row(row)


def list_contents(brand_id: int | None = None, kind: str | None = None, limit: int = 100) -> list[dict]:
    sql = "SELECT c.*, b.name AS brand_name FROM contents c JOIN brands b ON b.id = c.brand_id WHERE 1 = 1"
    args: list = []
    if brand_id is not None:
        sql += " AND c.brand_id = ?"; args.append(brand_id)
    if kind:
        sql += " AND c.kind = ?"; args.append(kind)
    with db.connect() as conn:
        return [_row(r) for r in conn.execute(sql + " ORDER BY c.id DESC LIMIT ?", (*args, limit))]


def recent_titles(brand_id: int, limit: int = 60) -> list[str]:
    with db.connect() as conn:
        rows = conn.execute("SELECT title FROM contents WHERE brand_id = ? AND title != '' ORDER BY id DESC LIMIT ?",
                            (brand_id, limit)).fetchall()
    return [r["title"] for r in rows]


def create(brand_id: int, kind: str, title: str, body: str = "", idea_id: int | None = None, engine: str = "",
           status: str = "ready", meta: dict | None = None) -> dict:
    if kind not in KINDS: raise ValueError(f"Loại nội dung không hợp lệ: {kind}")
    now = db.now_iso()
    with db.connect() as conn:
        cur = conn.execute(
            "INSERT INTO contents (brand_id, idea_id, kind, title, body, engine, status, meta_json, created_at, updated_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (brand_id, idea_id, kind, title[:300], body, engine, status, json.dumps(meta or {}, ensure_ascii=False), now, now))
        content_id = cur.lastrowid
    return get(content_id)


def update(content_id: int, changes: dict) -> dict:
    """Sửa tiêu đề, nội dung, trạng thái; ``meta`` được gộp từng khoá (vd chỉ thay ``variants``)."""
    current = get(content_id)
    fields: dict = {}
    if "title" in changes:
        title = (changes["title"] or "").strip()
        if not title: raise ValueError("Tiêu đề không được để trống")
        fields["title"] = title[:300]
    if "body" in changes: fields["body"] = changes["body"] or ""
    if "status" in changes:
        if changes["status"] not in STATUSES: raise ValueError("Trạng thái không hợp lệ")
        fields["status"] = changes["status"]
    if "error" in changes: fields["error"] = changes["error"] or ""
    for key in ("media_path", "thumb_path", "aspect", "engine", "project_dir"):     # do engine video ghi
        if key in changes: fields[key] = str(changes[key] or "")
    if "duration_s" in changes: fields["duration_s"] = None if changes["duration_s"] is None else float(changes["duration_s"])
    if "meta" in changes:
        if not isinstance(changes["meta"], dict): raise ValueError("meta phải là đối tượng JSON")
        fields["meta_json"] = json.dumps({**current["meta"], **changes["meta"]}, ensure_ascii=False)
    if not fields: return current
    fields["updated_at"] = db.now_iso()
    with db.connect() as conn:
        conn.execute(f"UPDATE contents SET {', '.join(f'{k} = ?' for k in fields)} WHERE id = ?",
                     (*fields.values(), content_id))
    return get(content_id)


def delete(content_id: int) -> None:
    get(content_id)
    with db.connect() as conn:
        conn.execute("UPDATE ideas SET status = 'new', used_content_id = NULL WHERE used_content_id = ?", (content_id,))
        conn.execute("DELETE FROM contents WHERE id = ?", (content_id,))
