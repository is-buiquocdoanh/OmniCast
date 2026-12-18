"""Kết nối (đăng nhập OAuth) với nền tảng: app của nền tảng, phiên OAuth, lưu kết nối + token, lấy ``Auth`` cho một kênh.

- Thông tin app (client id/secret) lưu ở ``secrets["apps"][<connection_platform>]`` — một app dùng cho mọi tài khoản.
- Token của từng kết nối lưu ở ``secrets["connection:<id>"]``; bảng ``connections`` chỉ có metadata.
"""
from __future__ import annotations

import secrets as pysecrets
import threading
import time

from omnicast.channels import service as channels
from omnicast.platforms import base
from omnicast.storage import db, secrets

OAUTH_TTL = 600                      # phiên đăng nhập hết hạn sau 10 phút
_pending: dict[str, dict] = {}
_lock = threading.Lock()
CONNECTION_LABELS = {"facebook": "Facebook", "youtube": "YouTube", "tiktok": "TikTok", "mock": "Giả lập"}


# ── App của nền tảng ─────────────────────────────────────────────────────────
def apps() -> dict:
    return secrets.get("apps", {}) or {}


def app(connection_platform: str) -> dict:
    return dict(apps().get(connection_platform) or {})


def save_apps(changes: dict) -> None:
    """Gộp cấu hình app; ô trống giữ giá trị cũ (để không phải nhập lại secret). Chỉ nhận khoá adapter khai báo."""
    data = apps()
    for cp, incoming in (changes or {}).items():
        adapter = base.adapter_for_connection(cp)
        current = dict(data.get(cp) or {})
        for key, value in (incoming or {}).items():
            if key not in adapter.app_fields or value is None:
                continue
            value = str(value).strip()
            # Ô trống giữ giá trị cũ — chỉ áp dụng cho secret (để không phải nhập lại); ô khác được xoá về rỗng
            if value or not key.endswith("secret") or key not in current:
                current[key] = value
        data[cp] = current
    secrets.put("apps", data)


def app_status(redirect_base: str) -> dict:
    """Cho giao diện: app nào đã cấu hình, Redirect URI cần khai báo. KHÔNG trả secret (chỉ trả ID công khai)."""
    out = {}
    for adapter in base.REGISTRY.values():
        cp = adapter.connection_platform
        cfg = app(cp)
        public = {k: cfg.get(k, "") for k in adapter.app_fields if not k.endswith("secret")}
        out[cp] = {"label": CONNECTION_LABELS.get(cp, cp), "fields": list(adapter.app_fields), "public": public,
                   "configured": all(cfg.get(k) for k in adapter.app_fields if k in getattr(adapter, "required_fields", ())),
                   "redirect_uri": redirect_uri(redirect_base, cp)}
    return out


def redirect_uri(redirect_base: str, connection_platform: str) -> str:
    return f"{redirect_base.rstrip('/')}/api/oauth/{connection_platform}/callback"


# ── OAuth ────────────────────────────────────────────────────────────────────
def start(connection_platform: str, redirect_base: str) -> str:
    adapter = base.adapter_for_connection(connection_platform)
    cfg = app(connection_platform)
    missing = [k for k in getattr(adapter, "required_fields", ()) if not cfg.get(k)]
    if missing:
        raise ValueError(f"Hãy nhập {', '.join(missing)} của app {CONNECTION_LABELS.get(connection_platform)} trước")
    state = pysecrets.token_urlsafe(32)
    redirect = redirect_uri(redirect_base, connection_platform)
    url, extra = adapter.oauth_url(cfg, state, redirect)
    with _lock:
        now = time.time()
        for k in [k for k, v in _pending.items() if now - v["created"] > OAUTH_TTL]:
            _pending.pop(k, None)
        _pending[state] = {"cp": connection_platform, "redirect": redirect, "extra": extra, "created": now}
    return url


def finish(connection_platform: str, state: str, code: str) -> dict:
    """Callback OAuth: đổi code lấy token, lưu kết nối (cập nhật nếu đã có cùng tài khoản), thêm/cập nhật kênh."""
    with _lock:
        info = _pending.pop(state, None)
    if not info or info["cp"] != connection_platform or time.time() - info["created"] > OAUTH_TTL:
        raise ValueError("Phiên đăng nhập hết hạn hoặc không hợp lệ. Hãy bấm kết nối lại.")
    adapter = base.adapter_for_connection(connection_platform)
    result = adapter.oauth_callback(app(connection_platform), code, info["redirect"], info["extra"])
    return save_connection(connection_platform, result)


def save_connection(connection_platform: str, result: base.ConnectionResult) -> dict:
    now = db.now_iso()
    with db.connect() as conn:
        row = conn.execute("SELECT id FROM connections WHERE platform = ? AND external_id = ?",
                           (connection_platform, result.external_id)).fetchone()
        if row:
            conn_id = row["id"]
            conn.execute("UPDATE connections SET account_name = ?, status = 'ok', expires_at = ?, scopes = ?, note = '',"
                         " updated_at = ? WHERE id = ?", (result.account_name, result.expires_at, result.scopes, now, conn_id))
        else:
            conn_id = conn.execute(
                "INSERT INTO connections (platform, account_name, external_id, status, expires_at, scopes, created_at, updated_at)"
                " VALUES (?, ?, ?, 'ok', ?, ?, ?, ?)",
                (connection_platform, result.account_name, result.external_id, result.expires_at, result.scopes, now, now)
            ).lastrowid
    secrets.put(f"connection:{conn_id}", result.secret)
    for info in result.channels:
        channels.upsert_channel(info, connection_id=conn_id)
    return get(conn_id)


# ── Đọc / sửa kết nối ────────────────────────────────────────────────────────
def _with_channels(row: dict) -> dict:
    row["channels"] = [c for c in channels.list_channels() if c["connection_id"] == row["id"]]
    row["label"] = CONNECTION_LABELS.get(row["platform"], row["platform"])
    return row


def get(conn_id: int) -> dict:
    with db.connect() as conn:
        row = conn.execute("SELECT * FROM connections WHERE id = ?", (conn_id,)).fetchone()
    if not row: raise LookupError("Không tìm thấy kết nối")
    return _with_channels(dict(row))


def list_connections() -> list[dict]:
    with db.connect() as conn:
        rows = conn.execute("SELECT * FROM connections ORDER BY platform, account_name COLLATE NOCASE").fetchall()
    return [_with_channels(dict(r)) for r in rows]


def set_status(conn_id: int, status: str, note: str = "") -> None:
    with db.connect() as conn:
        conn.execute("UPDATE connections SET status = ?, note = ?, updated_at = ? WHERE id = ?",
                     (status, note[:500], db.now_iso(), conn_id))


def auth(conn_id: int) -> base.Auth:
    row = get(conn_id)
    secret = secrets.get(f"connection:{conn_id}")
    if not secret:
        raise base.PlatformError(f"Kết nối {row['label']} '{row['account_name']}' không còn token — hãy kết nối lại",
                                 code="no_token")
    return base.Auth(app=app(row["platform"]), secret=dict(secret),
                     save=lambda s, cid=conn_id: secrets.put(f"connection:{cid}", s))


def auth_for_channel(channel: dict) -> base.Auth:
    if not channel.get("connection_id"):
        if channel["platform"] == "mock":
            return base.Auth(app={}, secret={})
        raise base.PlatformError(f"Kênh '{channel['name']}' chưa gắn với kết nối nào — vào Kết nối để kết nối lại",
                                 code="no_connection")
    return auth(channel["connection_id"])


def refresh(conn_id: int) -> dict:
    """Lấy lại danh sách kênh (vd Page mới được cấp quyền). Lỗi token → đánh dấu kết nối lỗi."""
    row = get(conn_id)
    adapter = base.adapter_for_connection(row["platform"])
    try:
        infos = adapter.refresh_channels(auth(conn_id))
    except base.PlatformError as exc:
        set_status(conn_id, "error", str(exc))
        raise
    for info in infos:
        channels.upsert_channel(info, connection_id=conn_id)
    set_status(conn_id, "ok")
    return get(conn_id)


def delete(conn_id: int) -> None:
    """Xoá kết nối + token. Kênh vẫn giữ (để giữ lịch sử bài đăng) nhưng không đăng được tới khi kết nối lại."""
    get(conn_id)
    with db.connect() as conn:
        conn.execute("DELETE FROM connections WHERE id = ?", (conn_id,))
    data = secrets.read()
    data.pop(f"connection:{conn_id}", None)
    secrets.write(data)
