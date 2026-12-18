"""Bài đăng (``posts``) = một nội dung trên một kênh. Hàng đợi, duyệt, lên lịch, đăng qua adapter, thử lại.

Vòng đời (giống ClipForge publishing/queue.py):
    draft ─► pending_review ─► scheduled ─► publishing ─► published
       ▲            │ (bỏ duyệt)    │             └──► failed ─► (thử lại) scheduled / publishing
       └────────────┴───────────────┘
- Thương hiệu duyệt tay → bài mới ở ``pending_review``; tự duyệt → ``scheduled`` luôn.
- TikTok đăng thẳng (``options.mode = direct``) KHÔNG BAO GIỜ tự đăng: người dùng xác nhận từng bài (``needs_confirm``).
- Server tắt giữa lúc đăng → bài ``publishing`` chuyển ``failed`` (không tự đăng lại để tránh trùng).
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta

from omnicast.brands import service as brands
from omnicast.channels import service as channels
from omnicast.content import store
from omnicast.platforms import base, connections
from omnicast.storage import db

log = logging.getLogger("omnicast.publishing")

STATUSES = ("draft", "pending_review", "scheduled", "publishing", "published", "failed")
TRANSITIONS = {
    "draft": {"pending_review", "scheduled"},
    "pending_review": {"scheduled", "draft"},
    "scheduled": {"publishing", "draft", "pending_review"},
    "publishing": {"published", "failed"},
    "failed": {"publishing", "scheduled", "draft"},
    "published": set(),
}
EDITABLE = {"caption", "title", "link", "scheduled_at", "options"}
CHANNEL_TO_VARIANT = {"facebook_page": "facebook", "youtube_channel": "youtube", "tiktok_account": "tiktok", "mock": "facebook"}
CONTENT_TO_POST_KIND = {"article": "text", "image": "image", "carousel": "image", "video": "video"}
DEFAULT_TIMES = ["08:00", "12:00", "19:30"]


# ── Tiện ích ─────────────────────────────────────────────────────────────────
def parse_time(value: str) -> datetime:
    """ISO 8601 bắt buộc có múi giờ (giờ hẹn không mơ hồ khi máy đổi múi giờ)."""
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"Giờ hẹn không hợp lệ: {value}") from exc
    if dt.tzinfo is None: raise ValueError("Giờ hẹn phải kèm múi giờ")
    return dt


def _norm_time(value: str | None) -> str | None:
    return parse_time(value).astimezone().isoformat(timespec="seconds") if value else None


def needs_confirm(post: dict) -> bool:
    return post.get("platform") == "tiktok_account" and (post.get("options") or {}).get("mode") == "direct"


def _row(row) -> dict:
    data = dict(row)
    data["options"] = json.loads(data.pop("options_json") or "{}")
    data["needs_confirm"] = needs_confirm(data)
    return data


SELECT = ("SELECT p.*, c.name AS channel_name, c.platform AS platform, c.handle AS channel_handle, b.name AS brand_name,"
          " ct.title AS content_title FROM posts p JOIN channels c ON c.id = p.channel_id"
          " LEFT JOIN brands b ON b.id = p.brand_id LEFT JOIN contents ct ON ct.id = p.content_id")


def get(post_id: int) -> dict:
    with db.connect() as conn:
        row = conn.execute(SELECT + " WHERE p.id = ?", (post_id,)).fetchone()
    if not row: raise LookupError("Không tìm thấy bài đăng")
    return _row(row)


def list_posts(brand_id: int | None = None, channel_id: int | None = None, status: str | list[str] | None = None,
               start: str | None = None, end: str | None = None, content_id: int | None = None, limit: int = 500) -> list[dict]:
    sql, args = SELECT + " WHERE 1 = 1", []
    for col, val in (("p.brand_id", brand_id), ("p.channel_id", channel_id), ("p.content_id", content_id)):
        if val is not None:
            sql += f" AND {col} = ?"; args.append(val)
    if status:
        statuses = [status] if isinstance(status, str) else list(status)
        sql += f" AND p.status IN ({','.join('?' * len(statuses))})"; args += statuses
    # So sánh theo thời điểm thật (julianday) vì chuỗi ISO khác múi giờ không so trực tiếp được
    if start:
        sql += " AND julianday(p.scheduled_at) >= julianday(?)"; args.append(start)
    if end:
        sql += " AND julianday(p.scheduled_at) < julianday(?)"; args.append(end)
    sql += " ORDER BY (p.scheduled_at IS NULL), julianday(p.scheduled_at), p.id LIMIT ?"
    with db.connect() as conn:
        return [_row(r) for r in conn.execute(sql, (*args, limit))]


def next_slot(channel: dict, after: datetime | None = None, taken: set[str] | None = None) -> str:
    """Khung giờ đăng mặc định kế tiếp của kênh (``settings.post_times``) chưa có bài nào."""
    times = (channel.get("settings") or {}).get("post_times") or DEFAULT_TIMES
    after = after or datetime.now().astimezone()
    with db.connect() as conn:
        used = {r[0] for r in conn.execute(
            "SELECT scheduled_at FROM posts WHERE channel_id = ? AND status NOT IN ('failed', 'draft') AND scheduled_at IS NOT NULL",
            (channel["id"],))}
    used = {_norm_time(t) for t in used} | (taken or set())
    for day in range(0, 60):
        date = (after + timedelta(days=day)).date()
        for t in sorted(times):
            hh, mm = map(int, t.split(":"))
            cand = after.replace(year=date.year, month=date.month, day=date.day, hour=hh, minute=mm, second=0, microsecond=0)
            iso = cand.isoformat(timespec="seconds")
            if cand > after + timedelta(minutes=5) and iso not in used:
                return iso
    return (after + timedelta(hours=1)).isoformat(timespec="seconds")


# ── Tạo bài đăng từ nội dung ─────────────────────────────────────────────────
def check_channel(channel: dict, kind: str) -> str:
    """'' nếu kênh nhận được loại bài này, không thì lý do (tiếng Việt)."""
    try:
        adapter = base.get_adapter(channel["platform"])
        base.check_capability(adapter, base.PostRequest(kind=kind))
    except base.PlatformError as exc:
        return str(exc)
    if channel["platform"] != "mock" and not channel.get("connection_id"):
        return "Kênh chưa gắn với kết nối nào"
    return ""


def create_from_content(content_id: int, channel_ids: list[int], scheduled_at: str | None = None,
                        options: dict | None = None, origin: str = "manual") -> list[dict]:
    """Tạo bài đăng cho từng kênh. Caption lấy từ biến thể của nền tảng; giờ = ``scheduled_at`` hoặc khung giờ kế tiếp của kênh."""
    content = store.get(content_id)
    if content["status"] != "ready": raise ValueError("Nội dung chưa sẵn sàng để đăng")
    brand = brands.get_brand(content["brand_id"])
    kind = CONTENT_TO_POST_KIND[content["kind"]]
    if not channel_ids: raise ValueError("Hãy chọn ít nhất một kênh")
    variants = content["meta"].get("variants") or {}
    when = _norm_time(scheduled_at)
    status = "scheduled" if brand["approval"] == "auto" else "pending_review"
    created, taken = [], set()
    for cid in dict.fromkeys(channel_ids):
        ch = channels.get_channel(int(cid))
        if ch["brand_id"] != brand["id"]:
            raise ValueError(f"Kênh '{ch['name']}' không thuộc thương hiệu {brand['name']}")
        if reason := check_channel(ch, kind):
            raise ValueError(f"{ch['name']}: {reason}")
        v = variants.get(CHANNEL_TO_VARIANT[ch["platform"]]) or {}
        caption = v.get("text") or content["body"]
        title = v.get("title") or content["title"]
        opts = _default_options(ch) | (options or {})
        slot = when or next_slot(ch, taken=taken)
        taken.add(slot)
        now = db.now_iso()
        with db.connect() as conn:
            pid = conn.execute(
                "INSERT INTO posts (content_id, channel_id, brand_id, kind, caption, title, media_path, link, options_json,"
                " scheduled_at, status, origin, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (content_id, ch["id"], brand["id"], kind, caption, title, media_for(content, ch), content["meta"].get("link", ""),
                 json.dumps(opts, ensure_ascii=False), slot, status, origin, now, now)).lastrowid
        created.append(get(pid))
    return created


def media_for(content: dict, channel: dict) -> str:
    """Video: kênh đặt "video_format = landscape" (YouTube video dài) → bản 16:9 nếu đã có; còn lại bản chính (9:16)."""
    renditions = content["meta"].get("renditions") or {}
    if content["kind"] == "video" and (channel.get("settings") or {}).get("video_format") == "landscape":
        return renditions.get("16:9") or content["media_path"]
    return content["media_path"]


def _default_options(channel: dict) -> dict:
    s = channel.get("settings") or {}
    if channel["platform"] == "youtube_channel":
        return {"privacy": s.get("youtube_privacy", "private"), "made_for_kids": bool(s.get("made_for_kids", False))}
    if channel["platform"] == "tiktok_account":
        return {"mode": s.get("tiktok_mode", "inbox")}         # mặc định hộp nháp (được phép tự động)
    return {}


# ── Sửa, chuyển trạng thái ───────────────────────────────────────────────────
def update(post_id: int, changes: dict) -> dict:
    post = get(post_id)
    if post["status"] in ("publishing", "published"): raise ValueError("Bài đã/đang đăng — không sửa được")
    bad = set(changes) - EDITABLE
    if bad: raise ValueError(f"Không sửa được trường: {', '.join(sorted(bad))}")
    fields = {}
    for k in ("caption", "title", "link"):
        if k in changes: fields[k] = str(changes[k] or "")
    if "scheduled_at" in changes: fields["scheduled_at"] = _norm_time(changes["scheduled_at"])
    if "options" in changes:
        if not isinstance(changes["options"], dict): raise ValueError("options phải là đối tượng JSON")
        opts = {**post["options"], **changes["options"]}
        opts.pop("confirmed", None)                 # xác nhận TikTok chỉ có hiệu lực khi bấm Đăng — không lưu
        fields["options_json"] = json.dumps(opts, ensure_ascii=False)
    if not fields: return post
    fields["updated_at"] = db.now_iso()
    with db.connect() as conn:
        conn.execute(f"UPDATE posts SET {', '.join(f'{k} = ?' for k in fields)} WHERE id = ?", (*fields.values(), post_id))
    return get(post_id)


def transition(post_id: int, target: str, **extra) -> dict:
    if target not in STATUSES: raise ValueError("Trạng thái không hợp lệ")
    with db.connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT status FROM posts WHERE id = ?", (post_id,)).fetchone()
        if not row: raise LookupError("Không tìm thấy bài đăng")
        if target != row["status"] and target not in TRANSITIONS[row["status"]]:
            raise ValueError(f"Không thể chuyển từ '{row['status']}' sang '{target}'")
        values = {"status": target, "updated_at": db.now_iso(), **extra}
        conn.execute(f"UPDATE posts SET {', '.join(f'{k} = ?' for k in values)} WHERE id = ?", (*values.values(), post_id))
    return get(post_id)


def approve(post_id: int, scheduled_at: str | None = None) -> dict:
    """Duyệt → đã lên lịch. Không có giờ thì giữ giờ cũ; giờ cũ đã qua → đăng ở lượt kế tiếp của bộ lập lịch."""
    post = get(post_id)
    when = _norm_time(scheduled_at) or post["scheduled_at"] or db.now_iso()
    return transition(post_id, "scheduled", scheduled_at=when)


def unapprove(post_id: int) -> dict:
    return transition(post_id, "pending_review")


def delete(post_id: int) -> None:
    post = get(post_id)
    if post["status"] == "publishing": raise ValueError("Bài đang đăng — chờ xong rồi xoá")
    with db.connect() as conn:
        conn.execute("DELETE FROM posts WHERE id = ?", (post_id,))


# ── Đăng ─────────────────────────────────────────────────────────────────────
def claim(post_id: int) -> dict:
    """Giành quyền đăng (nguyên tử) — chặn hai luồng cùng đăng một bài."""
    with db.connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
        row = conn.execute("SELECT status FROM posts WHERE id = ?", (post_id,)).fetchone()
        if not row: raise LookupError("Không tìm thấy bài đăng")
        if row["status"] not in ("scheduled", "failed"):
            raise ValueError("Bài này chưa được duyệt hoặc đang được xử lý")
        conn.execute("UPDATE posts SET status = 'publishing', attempts = attempts + 1, error = '', updated_at = ? WHERE id = ?",
                     (db.now_iso(), post_id))
        attempt = conn.execute("INSERT INTO post_attempts (post_id, started_at) VALUES (?, ?)", (post_id, db.now_iso())).lastrowid
    return {**get(post_id), "attempt_id": attempt}


def finish(post_id: int, attempt_id: int, result: base.PostResult | None = None, error: str = "") -> dict:
    now = db.now_iso()
    with db.connect() as conn:
        if error:
            conn.execute("UPDATE posts SET status = 'failed', error = ?, updated_at = ? WHERE id = ? AND status = 'publishing'",
                         (error[:2000], now, post_id))
        else:
            # Lịch hiển thị đúng lúc bài thật sự lên (vd "Đăng ngay" sớm hơn giờ hẹn)
            label = {"inbox": "Đã gửi vào hộp nháp", "processing": "Nền tảng đang xử lý"}.get(result.status, "")
            note = " · ".join(x for x in (label, result.note) if x)
            conn.execute("UPDATE posts SET status = 'published', external_post_id = ?, external_url = ?, result_note = ?,"
                         " published_at = ?, scheduled_at = ?, updated_at = ? WHERE id = ? AND status = 'publishing'",
                         (result.external_post_id, result.url, note[:1000], now, now, now, post_id))
        conn.execute("UPDATE post_attempts SET finished_at = ?, ok = ?, response_json = ?, error = ? WHERE id = ?",
                     (now, 0 if error else 1, json.dumps({} if error else {"id": result.external_post_id, "url": result.url,
                      "status": result.status, "note": result.note}, ensure_ascii=False), error[:2000], attempt_id))
    return get(post_id)


def build_request(post: dict, confirm: dict | None = None) -> base.PostRequest:
    opts = dict(post["options"])
    if confirm:                                # chỉ đến từ người dùng bấm xác nhận trên giao diện
        opts.update(confirmed=True, privacy=confirm.get("privacy", ""))
    return base.PostRequest(kind=post["kind"], caption=post["caption"], title=post["title"],
                            media_path=_media_path(post["media_path"]), link=post["link"], options=opts)


def _media_path(ref: str) -> str:
    """'output:x.mp4' → đường dẫn thật trong thư mục output; đường dẫn tuyệt đối giữ nguyên."""
    from omnicast import config
    if ref.startswith("output:"):
        return str(config.OUTPUT_DIR / ref.split(":", 1)[1])
    return ref


def publish_now(post_id: int, confirm: dict | None = None) -> dict:
    """Giành quyền → đăng → ghi kết quả. TikTok đăng thẳng cần ``confirm = {"privacy": ...}`` từ người dùng."""
    post = get(post_id)
    if post["needs_confirm"] and not confirm:
        raise ValueError("Bài TikTok đăng thẳng cần bạn xác nhận và tự chọn quyền riêng tư")
    claimed = claim(post_id)
    channel: dict = {}
    try:
        channel = channels.get_channel(claimed["channel_id"])
        adapter = base.get_adapter(channel["platform"])
        result = adapter.publish(channel, build_request(claimed, confirm), connections.auth_for_channel(channel))
    except Exception as exc:  # noqa: BLE001 — mọi lỗi đều phải ghi vào bài để người dùng thấy
        if isinstance(exc, base.PlatformError) and exc.code in ("no_token", "invalid_grant", "expired") and channel.get("connection_id"):
            connections.set_status(channel["connection_id"], "error", str(exc))
        log.warning("Đăng bài %s lỗi: %s", post_id, exc)
        return finish(post_id, claimed["attempt_id"], error=str(exc) or type(exc).__name__)
    return finish(post_id, claimed["attempt_id"], result=result)


def due(now: datetime | None = None) -> list[dict]:
    now = now or datetime.now().astimezone()
    return [p for p in list_posts(status="scheduled", end=now.isoformat()) if not p["needs_confirm"]]


def run_due(now: datetime | None = None) -> int:
    """Đăng các bài đã đến giờ (TikTok đăng thẳng bị bỏ qua — phải xác nhận). Trả về số bài đăng thành công."""
    ok = 0
    for post in due(now):
        try:
            ok += publish_now(post["id"])["status"] == "published"
        except ValueError as exc:          # bị luồng khác giành mất
            log.info("Bỏ qua bài %s: %s", post["id"], exc)
    return ok


def recover_stuck() -> int:
    with db.connect() as conn:
        ids = [r[0] for r in conn.execute("SELECT id FROM posts WHERE status = 'publishing'")]
        conn.execute("UPDATE posts SET status = 'failed', error = 'Server khởi động lại khi đang đăng — kiểm tra trên nền tảng "
                     "trước khi thử lại (tránh đăng trùng)', updated_at = ? WHERE status = 'publishing'", (db.now_iso(),))
        conn.execute("UPDATE post_attempts SET finished_at = ?, ok = 0, error = 'Bị gián đoạn' WHERE finished_at IS NULL",
                     (db.now_iso(),))
    return len(ids)


def attempts(post_id: int) -> list[dict]:
    with db.connect() as conn:
        rows = conn.execute("SELECT * FROM post_attempts WHERE post_id = ? ORDER BY id DESC", (post_id,)).fetchall()
    return [{**dict(r), "response": json.loads(r["response_json"] or "{}")} for r in rows]


def stats() -> dict:
    today = datetime.now().astimezone().replace(hour=0, minute=0, second=0, microsecond=0)
    tomorrow = today + timedelta(days=1)
    with db.connect() as conn:
        count = lambda sql, *a: conn.execute(sql, a).fetchone()[0]
        return {
            "pending_review": count("SELECT COUNT(*) FROM posts WHERE status = 'pending_review'"),
            "scheduled": count("SELECT COUNT(*) FROM posts WHERE status = 'scheduled'"),
            "failed": count("SELECT COUNT(*) FROM posts WHERE status = 'failed'"),
            "today": count("SELECT COUNT(*) FROM posts WHERE julianday(scheduled_at) >= julianday(?) AND"
                           " julianday(scheduled_at) < julianday(?) AND status IN ('scheduled', 'published')",
                           today.isoformat(), tomorrow.isoformat()),
            "published_today": count("SELECT COUNT(*) FROM posts WHERE status = 'published' AND"
                                     " julianday(published_at) >= julianday(?)", today.isoformat()),
        }
