"""Thương hiệu: một "kênh nội dung" logic (lĩnh vực, đối tượng, giọng văn…). Mọi nội dung đều thuộc một thương hiệu."""
from __future__ import annotations

import json
import re
import unicodedata

from omnicast.storage import db

APPROVALS = ("manual", "auto")
# Khoá hồ sơ được phép (xem docs/03-mo-hinh-du-lieu.md); khoá lạ bị bỏ để hồ sơ không phình rác
PROFILE_KEYS = {
    "audience", "tone", "style_samples", "banned_words", "default_hashtags", "topics",
    "style_notes", "cta", "voice", "video", "research", "ai",
}


def slugify(text: str) -> str:
    """'Bếp nhà Mai' → 'bep-nha-mai' (bỏ dấu tiếng Việt, kể cả đ)."""
    text = text.replace("đ", "d").replace("Đ", "D")
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:60] or "thuong-hieu"


def _row(row) -> dict:
    data = dict(row)
    data["profile"] = json.loads(data.pop("profile_json") or "{}")
    data["active"] = bool(data["active"])
    return data


def _clean_profile(profile: dict | None) -> dict:
    if profile is None: return {}
    if not isinstance(profile, dict): raise ValueError("Hồ sơ thương hiệu phải là đối tượng JSON")
    return {k: v for k, v in profile.items() if k in PROFILE_KEYS}


def _unique_slug(conn, base: str, exclude_id: int | None = None) -> str:
    slug, n = base, 2
    while True:
        row = conn.execute("SELECT id FROM brands WHERE slug = ?", (slug,)).fetchone()
        if not row or row["id"] == exclude_id: return slug
        slug, n = f"{base}-{n}", n + 1


def list_brands(include_inactive: bool = True) -> list[dict]:
    sql = "SELECT b.*, (SELECT COUNT(*) FROM channels c WHERE c.brand_id = b.id) AS channel_count FROM brands b"
    if not include_inactive: sql += " WHERE b.active = 1"
    with db.connect() as conn:
        return [_row(r) for r in conn.execute(sql + " ORDER BY b.name COLLATE NOCASE")]


def get_brand(brand_id: int) -> dict:
    with db.connect() as conn:
        row = conn.execute("SELECT * FROM brands WHERE id = ?", (brand_id,)).fetchone()
    if not row: raise LookupError("Không tìm thấy thương hiệu")
    return _row(row)


def create_brand(name: str, niche: str = "", language: str = "vi", profile: dict | None = None,
                 approval: str = "manual") -> dict:
    name = (name or "").strip()
    if not name: raise ValueError("Tên thương hiệu không được để trống")
    if approval not in APPROVALS: raise ValueError("Chế độ duyệt phải là 'manual' hoặc 'auto'")
    now = db.now_iso()
    with db.connect() as conn:
        slug = _unique_slug(conn, slugify(name))
        cur = conn.execute(
            "INSERT INTO brands (slug, name, niche, language, profile_json, approval, created_at, updated_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (slug, name, niche.strip(), language or "vi", json.dumps(_clean_profile(profile), ensure_ascii=False),
             approval, now, now),
        )
        brand_id = cur.lastrowid
    return get_brand(brand_id)


def update_brand(brand_id: int, changes: dict) -> dict:
    """Sửa một phần: chỉ các khoá có trong ``changes``. ``profile`` được gộp (không thay toàn bộ)."""
    brand = get_brand(brand_id)
    fields: dict = {}
    if "name" in changes:
        name = (changes["name"] or "").strip()
        if not name: raise ValueError("Tên thương hiệu không được để trống")
        fields["name"] = name
    for key in ("niche", "language"):
        if key in changes: fields[key] = (changes[key] or "").strip()
    if "approval" in changes:
        if changes["approval"] not in APPROVALS: raise ValueError("Chế độ duyệt phải là 'manual' hoặc 'auto'")
        fields["approval"] = changes["approval"]
    if "active" in changes: fields["active"] = 1 if changes["active"] else 0
    if "profile" in changes:
        merged = {**brand["profile"], **_clean_profile(changes["profile"])}
        fields["profile_json"] = json.dumps(merged, ensure_ascii=False)
    if not fields: return brand
    fields["updated_at"] = db.now_iso()
    sets = ", ".join(f"{k} = ?" for k in fields)
    with db.connect() as conn:
        conn.execute(f"UPDATE brands SET {sets} WHERE id = ?", (*fields.values(), brand_id))
    return get_brand(brand_id)


def delete_brand(brand_id: int) -> None:
    """Xoá thương hiệu; kênh của nó không bị xoá mà trở thành 'chưa gán'."""
    get_brand(brand_id)
    with db.connect() as conn:
        conn.execute("DELETE FROM brands WHERE id = ?", (brand_id,))
