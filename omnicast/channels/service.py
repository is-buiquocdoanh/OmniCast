"""Kênh: một tài khoản cụ thể trên một nền tảng (Page FB, kênh YouTube, tài khoản TikTok), gán vào một thương hiệu."""
from __future__ import annotations

import json

from omnicast.platforms import base
from omnicast.storage import db


def _row(row) -> dict:
    data = dict(row)
    data["settings"] = json.loads(data.pop("settings_json") or "{}")
    data["active"] = bool(data["active"])
    return data


def list_channels(brand_id: int | None = None, unassigned: bool = False) -> list[dict]:
    sql, args = "SELECT c.*, b.name AS brand_name FROM channels c LEFT JOIN brands b ON b.id = c.brand_id", []
    if unassigned:
        sql += " WHERE c.brand_id IS NULL"
    elif brand_id is not None:
        sql += " WHERE c.brand_id = ?"; args.append(brand_id)
    with db.connect() as conn:
        return [_row(r) for r in conn.execute(sql + " ORDER BY c.platform, c.name COLLATE NOCASE", args)]


def get_channel(channel_id: int) -> dict:
    with db.connect() as conn:
        row = conn.execute("SELECT c.*, b.name AS brand_name FROM channels c LEFT JOIN brands b ON b.id = c.brand_id"
                           " WHERE c.id = ?", (channel_id,)).fetchone()
    if not row: raise LookupError("Không tìm thấy kênh")
    return _row(row)


def upsert_channel(info: base.ChannelInfo, connection_id: int | None = None, brand_id: int | None = None) -> dict:
    """Thêm kênh (hoặc cập nhật tên/ảnh nếu đã có cùng nền tảng + ID). Không đổi thương hiệu đã gán."""
    if info.platform not in base.CHANNEL_PLATFORMS: raise ValueError(f"Nền tảng không hỗ trợ: {info.platform}")
    if not info.external_id: raise ValueError("Thiếu ID kênh trên nền tảng")
    now = db.now_iso()
    with db.connect() as conn:
        if brand_id is not None and not conn.execute("SELECT 1 FROM brands WHERE id = ?", (brand_id,)).fetchone():
            raise LookupError("Không tìm thấy thương hiệu")
        conn.execute(
            "INSERT INTO channels (brand_id, connection_id, platform, external_id, name, handle, avatar_url,"
            " created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)"
            " ON CONFLICT (platform, external_id) DO UPDATE SET name = excluded.name, handle = excluded.handle,"
            " avatar_url = excluded.avatar_url, connection_id = COALESCE(excluded.connection_id, connection_id),"
            " updated_at = excluded.updated_at",
            (brand_id, connection_id, info.platform, info.external_id, info.name, info.handle, info.avatar_url, now, now),
        )
        row_id = conn.execute("SELECT id FROM channels WHERE platform = ? AND external_id = ?",
                              (info.platform, info.external_id)).fetchone()["id"]
    return get_channel(row_id)


def assign(channel_id: int, brand_id: int | None) -> dict:
    """Gán kênh vào thương hiệu (``None`` = bỏ gán)."""
    get_channel(channel_id)
    with db.connect() as conn:
        if brand_id is not None and not conn.execute("SELECT 1 FROM brands WHERE id = ?", (brand_id,)).fetchone():
            raise LookupError("Không tìm thấy thương hiệu")
        conn.execute("UPDATE channels SET brand_id = ?, updated_at = ? WHERE id = ?", (brand_id, db.now_iso(), channel_id))
    return get_channel(channel_id)


SETTING_KEYS = {"post_times", "youtube_privacy", "made_for_kids", "tiktok_mode", "video_format"}


def update_settings(channel_id: int, changes: dict) -> dict:
    """Cài đặt riêng của kênh: giờ đăng mặc định, quyền riêng tư YouTube, chế độ TikTok (inbox/direct)."""
    channel = get_channel(channel_id)
    if not isinstance(changes, dict): raise ValueError("settings phải là đối tượng JSON")
    clean = {k: v for k, v in changes.items() if k in SETTING_KEYS}
    if "post_times" in clean:
        times = [t.strip() for t in (clean["post_times"] or []) if str(t).strip()]
        for t in times:
            hh, _, mm = t.partition(":")
            if not (hh.isdigit() and mm.isdigit() and int(hh) < 24 and int(mm) < 60 and len(mm) == 2):
                raise ValueError(f"Giờ đăng không hợp lệ: {t} (dạng HH:MM)")
        clean["post_times"] = sorted({f"{int(t[:t.index(':')]):02d}:{t[-2:]}" for t in times})
    if "youtube_privacy" in clean and clean["youtube_privacy"] not in ("public", "unlisted", "private"):
        raise ValueError("Quyền riêng tư YouTube phải là public / unlisted / private")
    if "tiktok_mode" in clean and clean["tiktok_mode"] not in ("inbox", "direct"):
        raise ValueError("Chế độ TikTok phải là inbox (hộp nháp) hoặc direct (đăng thẳng, xác nhận từng bài)")
    if "video_format" in clean and clean["video_format"] not in ("vertical", "landscape"):
        raise ValueError("Khung video phải là vertical (9:16) hoặc landscape (16:9)")
    merged = {**channel["settings"], **clean}
    with db.connect() as conn:
        conn.execute("UPDATE channels SET settings_json = ?, updated_at = ? WHERE id = ?",
                     (json.dumps(merged, ensure_ascii=False), db.now_iso(), channel_id))
    return get_channel(channel_id)


def delete_channel(channel_id: int) -> None:
    get_channel(channel_id)
    with db.connect() as conn:
        conn.execute("DELETE FROM channels WHERE id = ?", (channel_id,))
