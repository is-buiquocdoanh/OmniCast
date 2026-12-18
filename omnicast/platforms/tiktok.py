"""TikTok Content Posting API: mỗi lần kết nối → một tài khoản TikTok (một kênh).

Chép từ ClipForge ``social/publish.py`` commit 545be41. Quy định TikTok (bắt buộc):
- Tự động hoá chỉ gửi HỘP NHÁP (``mode = inbox``) — người dùng hoàn tất trong app TikTok.
- Direct Post: hiện thông tin tài khoản (``creator_info``), người dùng TỰ chọn quyền riêng tư (không chọn sẵn) và
  xác nhận TỪNG bài (``options.confirmed``). App chưa audit chỉ được ``SELF_ONLY``.
"""
from __future__ import annotations

import hashlib
import secrets as pysecrets
import time
from pathlib import Path
from urllib.parse import urlencode

import httpx

from omnicast.media import probe
from omnicast.platforms import base
from omnicast.platforms.http import json_response

API = "https://open.tiktokapis.com"
SCOPES = "user.info.basic,video.publish,video.upload"
MB = 1024 * 1024


def chunk_plan(size: int) -> tuple[int, int]:
    """(chunk_size, total_chunk_count): chunk cuối gánh phần dư — ``count = floor(size/chunk)`` (lỗi từng gặp)."""
    if size <= 0: raise ValueError("Video rỗng")
    if size < 5 * MB: return size, 1
    chunk = min(64 * MB, max(5 * MB, size))
    return chunk, max(1, size // chunk)


class TikTokAdapter:
    platform = "tiktok_account"
    connection_platform = "tiktok"
    capabilities = {"video"}
    app_fields = ("client_key", "client_secret", "audited")
    required_fields = ("client_key", "client_secret")

    def oauth_url(self, app: dict, state: str, redirect_uri: str) -> tuple[str, dict]:
        verifier = pysecrets.token_urlsafe(64)
        challenge = hashlib.sha256(verifier.encode()).hexdigest()   # TikTok dùng hex (khác chuẩn PKCE base64url)
        params = {"client_key": app["client_key"], "scope": SCOPES, "response_type": "code", "redirect_uri": redirect_uri,
                  "state": state, "code_challenge": challenge, "code_challenge_method": "S256"}
        return f"https://www.tiktok.com/v2/auth/authorize/?{urlencode(params)}", {"verifier": verifier}

    def oauth_callback(self, app: dict, code: str, redirect_uri: str, extra: dict) -> base.ConnectionResult:
        token = httpx.post(f"{API}/v2/oauth/token/", data={
            "client_key": app["client_key"], "client_secret": app["client_secret"], "code": code,
            "grant_type": "authorization_code", "redirect_uri": redirect_uri, "code_verifier": extra.get("verifier", "")},
            headers={"Content-Type": "application/x-www-form-urlencoded"}, timeout=30).json()
        if not token.get("access_token"):
            raise base.PlatformError(f"TikTok đăng nhập thất bại: {token.get('error_description') or token.get('error')}")
        token["saved_at"] = time.time()
        auth = base.Auth(app=app, secret=token)
        info = self.refresh_channels(auth)[0]
        return base.ConnectionResult(account_name=info.name, external_id=info.external_id, channels=[info],
                                     scopes=str(token.get("scope") or SCOPES), secret=auth.secret)

    def _token(self, auth: base.Auth) -> str:
        t = auth.secret
        if not t.get("access_token"): raise base.PlatformError("Kết nối TikTok không còn token — hãy kết nối lại", code="no_token")
        if time.time() < t.get("saved_at", 0) + max(0, t.get("expires_in", 0) - 300):
            return t["access_token"]
        if not t.get("refresh_token"): raise base.PlatformError("Phiên TikTok hết hạn — hãy kết nối lại", code="expired")
        new = httpx.post(f"{API}/v2/oauth/token/", data={
            "client_key": auth.app.get("client_key"), "client_secret": auth.app.get("client_secret"),
            "grant_type": "refresh_token", "refresh_token": t["refresh_token"]},
            headers={"Content-Type": "application/x-www-form-urlencoded"}, timeout=30).json()
        if not new.get("access_token"):
            raise base.PlatformError(new.get("error_description") or "Không làm mới được phiên TikTok — hãy kết nối lại",
                                     code="expired")
        auth.secret = {**new, "saved_at": time.time()}
        auth.save(auth.secret)
        return new["access_token"]

    def _headers(self, auth: base.Auth) -> dict:
        return {"Authorization": f"Bearer {self._token(auth)}", "Content-Type": "application/json; charset=UTF-8"}

    def refresh_channels(self, auth: base.Auth) -> list[base.ChannelInfo]:
        user = json_response(httpx.get(f"{API}/v2/user/info/", params={"fields": "open_id,display_name,avatar_url"},
                                       headers={"Authorization": f"Bearer {self._token(auth)}"}, timeout=30),
                             "TikTok tài khoản").get("data", {}).get("user", {})
        if not user.get("open_id"): raise base.PlatformError("TikTok không trả về thông tin tài khoản")
        return [base.ChannelInfo(self.platform, user["open_id"], user.get("display_name", "TikTok"),
                                 avatar_url=user.get("avatar_url", ""))]

    def creator_info(self, auth: base.Auth) -> dict:
        """Thông tin bắt buộc hiển thị trước Direct Post: tên, ảnh, các mức riêng tư được phép, giới hạn thời lượng."""
        return json_response(httpx.post(f"{API}/v2/post/publish/creator_info/query/", headers=self._headers(auth), json={},
                                        timeout=30), "TikTok thông tin tài khoản").get("data", {})

    def publish(self, channel: dict, req: base.PostRequest, auth: base.Auth) -> base.PostResult:
        base.check_capability(self, req)
        path = Path(req.media_path)
        size = path.stat().st_size
        chunk, count = chunk_plan(size)
        source = {"source": "FILE_UPLOAD", "video_size": size, "chunk_size": chunk, "total_chunk_count": count}
        if req.options.get("mode", "inbox") == "inbox":
            init = json_response(httpx.post(f"{API}/v2/post/publish/inbox/video/init/", headers=self._headers(auth),
                                            json={"source_info": source}, timeout=30), "TikTok hộp nháp")
            self._upload(path, init["data"]["upload_url"], size, chunk, count)
            return base.PostResult(init["data"]["publish_id"], status="inbox",
                                   note="Đã gửi vào hộp nháp TikTok — mở thông báo trong app TikTok, dán caption rồi đăng.")
        # Direct Post
        if not req.options.get("confirmed"):
            raise ValueError("Bài TikTok đăng thẳng cần bạn xác nhận riêng từng bài")
        creator = self.creator_info(auth)
        privacy = req.options.get("privacy") or ""
        if privacy not in (creator.get("privacy_level_options") or []):
            raise ValueError("Hãy tự chọn mức riêng tư trong các lựa chọn TikTok cho phép tài khoản này")
        if not auth.app.get("audited") and privacy != "SELF_ONLY":
            raise ValueError("App TikTok chưa được audit: chỉ được đăng ở chế độ Chỉ mình tôi (SELF_ONLY)")
        limit = creator.get("max_video_post_duration_sec")
        if limit:
            duration = probe.probe(path).duration
            if duration > limit: raise ValueError(f"Video dài {duration:.0f}s, vượt giới hạn tài khoản TikTok ({limit}s)")
        o = req.options
        init = json_response(httpx.post(f"{API}/v2/post/publish/video/init/", headers=self._headers(auth), json={
            "post_info": {"title": req.caption[:2200], "privacy_level": privacy,
                          "disable_duet": bool(creator.get("duet_disabled")) or not o.get("allow_duet", False),
                          "disable_comment": bool(creator.get("comment_disabled")) or not o.get("allow_comment", False),
                          "disable_stitch": bool(creator.get("stitch_disabled")) or not o.get("allow_stitch", False),
                          "brand_content_toggle": bool(o.get("brand_content_toggle")),
                          "brand_organic_toggle": bool(o.get("brand_organic_toggle")), "is_aigc": bool(o.get("is_aigc"))},
            "source_info": source}, timeout=30), "TikTok đăng")
        self._upload(path, init["data"]["upload_url"], size, chunk, count)
        return base.PostResult(init["data"]["publish_id"], status="processing", note="TikTok đang xử lý video")

    @staticmethod
    def _upload(path: Path, url: str, size: int, chunk: int, count: int) -> None:
        with path.open("rb") as f:
            for i in range(count):
                start = i * chunk
                block = f.read(chunk if i < count - 1 else size - start)
                r = httpx.put(url, content=block, timeout=300, headers={
                    "Content-Type": "video/mp4", "Content-Length": str(len(block)),
                    "Content-Range": f"bytes {start}-{start + len(block) - 1}/{size}"})
                if r.is_error: raise base.PlatformError(f"TikTok báo lỗi khi tải video lên (HTTP {r.status_code})")

    def fetch_metrics(self, channel: dict, auth: base.Auth, since: str) -> list[dict]:
        return []                  # Giai đoạn 5


ADAPTER = base.register(TikTokAdapter())
