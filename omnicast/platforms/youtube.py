"""YouTube Data API v3: mỗi lần kết nối (tài khoản Google, chọn kênh trên màn hình Google) → một kênh.

Chép từ ClipForge ``social/publish.py`` commit 545be41 (OAuth offline, làm mới token, tải resumable có thử lại, thumbnail).
Thêm: đếm hạn mức API (10.000 đơn vị/ngày DÙNG CHUNG cả dự án Google — mọi kênh) để không đăng mù rồi lỗi.
"""
from __future__ import annotations

import json
import re
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode

import httpx

from omnicast.platforms import base
from omnicast.platforms.http import YOUTUBE_HINTS, json_response
from omnicast.storage import db

GOOGLE_AUTH = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN = "https://oauth2.googleapis.com/token"
API = "https://www.googleapis.com/youtube/v3"
UPLOAD = "https://www.googleapis.com/upload/youtube/v3/videos"
THUMBNAIL = "https://www.googleapis.com/upload/youtube/v3/thumbnails/set"
SCOPES = "https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube.readonly"
PRIVACY = ("public", "unlisted", "private")
CHUNK = 8 * 1024 * 1024          # bội số của 256 KB, trừ khúc cuối
RETRIES = 6
UPLOAD_COST, DEFAULT_QUOTA = 1600, 10000


def quota_day() -> str:
    """Hạn mức đặt lại lúc nửa đêm giờ Thái Bình Dương — xấp xỉ UTC-8 (không cần tzdata trên Windows)."""
    return (datetime.now(timezone.utc) - timedelta(hours=8)).date().isoformat()


def quota_used() -> int:
    with db.connect() as conn:
        row = conn.execute("SELECT value_json FROM settings WHERE key = ?", (f"youtube_quota:{quota_day()}",)).fetchone()
    return int(json.loads(row["value_json"])) if row else 0


def _quota_add(units: int) -> None:
    key = f"youtube_quota:{quota_day()}"
    with db.connect() as conn:
        conn.execute("INSERT INTO settings (key, value_json) VALUES (?, ?) ON CONFLICT (key) DO UPDATE SET"
                     " value_json = CAST(value_json AS INTEGER) + excluded.value_json", (key, str(units)))


def title_clean(text: str) -> str:
    text = re.sub(r"[<>]", "", text or "").strip()
    return text[:100].rsplit(" ", 1)[0] if len(text) > 100 else text


def description_clean(text: str) -> str:
    return re.sub(r"[<>]", "", text or "").encode("utf-8")[:5000].decode("utf-8", errors="ignore")


class YouTubeAdapter:
    platform = "youtube_channel"
    connection_platform = "youtube"
    capabilities = {"video"}
    app_fields = ("client_id", "client_secret", "daily_quota")
    required_fields = ("client_id", "client_secret")

    def oauth_url(self, app: dict, state: str, redirect_uri: str) -> tuple[str, dict]:
        # access_type=offline + prompt=consent: Google mới cấp refresh token để tự đăng về sau
        params = {"client_id": app["client_id"], "redirect_uri": redirect_uri, "state": state, "response_type": "code",
                  "scope": SCOPES, "access_type": "offline", "prompt": "consent"}
        return f"{GOOGLE_AUTH}?{urlencode(params)}", {}

    def oauth_callback(self, app: dict, code: str, redirect_uri: str, extra: dict) -> base.ConnectionResult:
        token = json_response(httpx.post(GOOGLE_TOKEN, data={
            "client_id": app["client_id"], "client_secret": app["client_secret"], "code": code,
            "grant_type": "authorization_code", "redirect_uri": redirect_uri}, timeout=30), "Google đăng nhập")
        if not token.get("refresh_token"):
            raise base.PlatformError("Google không cấp refresh token; gỡ quyền app trong tài khoản Google rồi kết nối lại")
        token["saved_at"] = time.time()
        auth = base.Auth(app=app, secret=token)
        infos = self.refresh_channels(auth)
        return base.ConnectionResult(account_name=infos[0].name, external_id=infos[0].external_id, channels=infos,
                                     scopes=SCOPES, secret=auth.secret)

    def _token(self, auth: base.Auth) -> str:
        t = auth.secret
        if not t.get("refresh_token"):
            raise base.PlatformError("Kết nối YouTube không còn token — hãy kết nối lại", code="no_token")
        if t.get("access_token") and time.time() < t.get("saved_at", 0) + max(0, t.get("expires_in", 0) - 300):
            return t["access_token"]
        r = httpx.post(GOOGLE_TOKEN, data={"client_id": auth.app.get("client_id"), "client_secret": auth.app.get("client_secret"),
                                           "grant_type": "refresh_token", "refresh_token": t["refresh_token"]}, timeout=30)
        new = r.json() if r.content else {}
        if not new.get("access_token"):
            if new.get("error") == "invalid_grant":
                raise base.PlatformError("Phiên YouTube đã hết hạn: vào Kết nối để kết nối lại. Màn hình đồng ý Google để ở "
                                         "chế độ Testing thì phiên chỉ dùng được 7 ngày — chuyển sang In production.",
                                         code="invalid_grant")
            raise base.PlatformError(str(new.get("error_description") or new.get("error") or "Không làm mới được phiên YouTube"))
        auth.secret = {**t, **new, "saved_at": time.time()}   # Google thường không trả lại refresh token
        auth.save(auth.secret)
        return new["access_token"]

    def refresh_channels(self, auth: base.Auth) -> list[base.ChannelInfo]:
        items = json_response(httpx.get(f"{API}/channels", params={"part": "snippet", "mine": "true"},
                                        headers={"Authorization": f"Bearer {self._token(auth)}"}, timeout=30),
                              "YouTube kênh").get("items") or []
        if not items:
            raise base.PlatformError(YOUTUBE_HINTS["youtubeSignupRequired"], code="youtubeSignupRequired")
        return [base.ChannelInfo(self.platform, c["id"], c.get("snippet", {}).get("title", "YouTube"),
                                 handle=c.get("snippet", {}).get("customUrl", ""),
                                 avatar_url=((c.get("snippet", {}).get("thumbnails") or {}).get("default") or {}).get("url", ""))
                for c in items]

    def publish(self, channel: dict, req: base.PostRequest, auth: base.Auth) -> base.PostResult:
        base.check_capability(self, req)
        privacy = req.options.get("privacy")
        if privacy not in PRIVACY:     # không truyền thì YouTube mặc định công khai → luôn phải chọn rõ
            raise ValueError("Hãy chọn quyền riêng tư cho video YouTube (public / unlisted / private)")
        limit = int(auth.app.get("daily_quota") or DEFAULT_QUOTA)
        if quota_used() + UPLOAD_COST > limit:
            raise base.PlatformError(f"Đã dùng ~{quota_used()}/{limit} đơn vị hạn mức YouTube hôm nay — để mai đăng tiếp",
                                     code="quota_local")
        path = Path(req.media_path)
        size = path.stat().st_size
        if size <= 0: raise ValueError("Video rỗng")
        body = {"snippet": {"title": title_clean(req.title or req.caption) or "Video",
                            "description": description_clean(req.caption), "categoryId": str(req.options.get("category", "22"))},
                "status": {"privacyStatus": privacy, "selfDeclaredMadeForKids": bool(req.options.get("made_for_kids"))}}
        init = httpx.post(UPLOAD, params={"uploadType": "resumable", "part": "snippet,status"}, json=body, timeout=60,
                          headers={"Authorization": f"Bearer {self._token(auth)}", "X-Upload-Content-Length": str(size),
                                   "X-Upload-Content-Type": "video/mp4"})
        if init.is_error: json_response(init, "YouTube")
        session = init.headers.get("location")
        if not session: raise base.PlatformError("YouTube không trả về địa chỉ tải video")
        _quota_add(UPLOAD_COST)
        video = self._upload(session, path, size, auth)
        video_id = video.get("id")
        if not video_id: raise base.PlatformError("YouTube không trả về mã video")
        actual = video.get("status", {}).get("privacyStatus", privacy)
        note = "" if actual == privacy else f"YouTube đang để {actual}, khác lựa chọn {privacy} — kiểm tra trong YouTube Studio."
        note += self._thumbnail(video_id, path, req.options.get("thumbnail"), auth)
        return base.PostResult(video_id, url=f"https://www.youtube.com/watch?v={video_id}", note=note.strip(), raw=video)

    def _upload(self, session: str, path: Path, size: int, auth: base.Auth) -> dict:
        """Tải theo khúc. Mất kết nối/5xx: hỏi server đã nhận tới đâu rồi gửi tiếp (không đoán)."""
        sent, retries, ask = 0, 0, False
        with path.open("rb") as source:
            while True:
                headers = {"Authorization": f"Bearer {self._token(auth)}"}
                try:
                    if ask:
                        r = httpx.put(session, headers={**headers, "Content-Range": f"bytes */{size}"}, content=b"", timeout=60)
                    else:
                        source.seek(sent)
                        chunk = source.read(CHUNK)
                        headers["Content-Range"] = f"bytes {sent}-{sent + len(chunk) - 1}/{size}"
                        r = httpx.put(session, headers=headers, content=chunk, timeout=300)
                except httpx.TransportError:
                    r = None
                if r is None or r.status_code in (500, 502, 503, 504):
                    retries += 1
                    if retries > RETRIES: raise base.PlatformError("YouTube: mất kết nối nhiều lần khi tải, hãy thử đăng lại")
                    time.sleep(2 ** retries)
                    ask = True
                    continue
                if r.status_code == 308:
                    received = r.headers.get("range")
                    new_sent = int(received.rsplit("-", 1)[1]) + 1 if received else 0
                    if new_sent > sent: retries = 0
                    sent, ask = new_sent, False
                    continue
                if r.status_code == 404: raise base.PlatformError("YouTube: phiên tải đã hết hạn, hãy thử đăng lại")
                return json_response(r, "YouTube tải video")

    def _thumbnail(self, video_id: str, video_path: Path, thumb: str | None, auth: base.Auth) -> str:
        """Gắn thumbnail (``options.thumbnail`` hoặc ``<video>.thumb.jpg``). Lỗi không làm hỏng lần đăng."""
        path = Path(thumb) if thumb else video_path.with_name(video_path.stem + ".thumb.jpg")
        if not path.is_file(): return ""
        try:
            r = httpx.post(THUMBNAIL, params={"videoId": video_id, "uploadType": "media"}, content=path.read_bytes(),
                           headers={"Authorization": f"Bearer {self._token(auth)}", "Content-Type": "image/jpeg"}, timeout=60)
        except httpx.HTTPError as exc:
            return f" Chưa gắn được thumbnail ({exc})."
        if r.status_code == 403:
            return " Chưa gắn được thumbnail: kênh cần xác minh số điện thoại (youtube.com/verify)."
        return " Chưa gắn được thumbnail." if r.is_error else " Đã gắn thumbnail."

    def fetch_metrics(self, channel: dict, auth: base.Auth, since: str) -> list[dict]:
        return []                  # Giai đoạn 5


ADAPTER = base.register(YouTubeAdapter())
