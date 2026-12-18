"""Facebook Page qua Graph API: một đăng nhập → mọi Page người dùng quản lý (mỗi Page một kênh, token riêng).

Chép từ ClipForge ``social/publish.py`` commit 545be41 (refresh_meta_pages, publish_meta, publish_meta_post…),
giữ các cách sửa lỗi đã kiểm chứng: trạng thái video đọc theo video_id; tiêu đề video dài qua ``meta_title``.
"""
from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import urlencode

import httpx

from omnicast.media import probe
from omnicast.platforms import base
from omnicast.platforms.http import json_response

GRAPH_DEFAULT = "v26.0"
SCOPES = "pages_show_list,pages_read_engagement,pages_manage_posts,business_management"


def meta_title(text: str, limit: int = 100) -> str:
    """Tiêu đề video: dòng đầu, bỏ link + hashtag, cắt ở ranh giới từ.

    Caption dài cắt thẳng 255 ký tự từng bị Meta trả "Invalid parameter" (emoji tính 2 đơn vị UTF-16 → vượt 255).
    """
    line = next((x.strip() for x in (text or "").splitlines() if x.strip()), "")
    line = re.sub(r"\s+", " ", re.sub(r"https?://\S+|#\S+", " ", line)).strip()
    if len(line) > limit:
        line = line[:limit].rsplit(" ", 1)[0].rstrip(" ,;:—-")
    return line or "Video"


class FacebookAdapter:
    platform = "facebook_page"
    connection_platform = "facebook"
    capabilities = {"text", "image", "video"}
    app_fields = ("app_id", "app_secret", "graph_version")
    required_fields = ("app_id", "app_secret")

    @staticmethod
    def _graph(app: dict) -> str:
        return f"https://graph.facebook.com/{app.get('graph_version') or GRAPH_DEFAULT}"

    # ── OAuth ──
    def oauth_url(self, app: dict, state: str, redirect_uri: str) -> tuple[str, dict]:
        version = app.get("graph_version") or GRAPH_DEFAULT
        params = {"client_id": app["app_id"], "redirect_uri": redirect_uri, "state": state, "response_type": "code",
                  "auth_type": "rerequest", "scope": SCOPES}
        return f"https://www.facebook.com/{version}/dialog/oauth?{urlencode(params)}", {}

    def oauth_callback(self, app: dict, code: str, redirect_uri: str, extra: dict) -> base.ConnectionResult:
        graph = self._graph(app)
        short = json_response(httpx.get(f"{graph}/oauth/access_token", params={
            "client_id": app["app_id"], "client_secret": app["app_secret"], "redirect_uri": redirect_uri, "code": code},
            timeout=30), "Facebook đăng nhập")
        # Đổi sang token dài hạn → token Page lấy từ đó không hết hạn (trừ khi đổi mật khẩu / gỡ quyền)
        long = json_response(httpx.get(f"{graph}/oauth/access_token", params={
            "grant_type": "fb_exchange_token", "client_id": app["app_id"], "client_secret": app["app_secret"],
            "fb_exchange_token": short["access_token"]}, timeout=30), "Facebook token dài hạn")
        user_token = long.get("access_token") or short["access_token"]
        me = json_response(httpx.get(f"{graph}/me", params={"fields": "id,name", "access_token": user_token}, timeout=30),
                           "Facebook tài khoản")
        auth = base.Auth(app=app, secret={"user_token": user_token, "pages": {}})
        infos = self.refresh_channels(auth)
        return base.ConnectionResult(account_name=me.get("name", "Facebook"), external_id=str(me.get("id", "")),
                                     channels=infos, scopes=SCOPES, secret=auth.secret)

    def _collection(self, url: str, params: dict | None) -> list[dict]:
        items: list[dict] = []
        while url:
            payload = json_response(httpx.get(url, params=params, timeout=30), "Facebook danh sách Page")
            items.extend(i for i in payload.get("data", []) if isinstance(i, dict))
            url, params = payload.get("paging", {}).get("next"), None
        return items

    def refresh_channels(self, auth: base.Auth) -> list[base.ChannelInfo]:
        """Page qua quyền cá nhân (/me/accounts) + Page trong các Business Portfolio được cấp quyền."""
        graph, token = self._graph(auth.app), auth.secret.get("user_token")
        if not token: raise base.PlatformError("Kết nối Facebook không còn token — hãy kết nối lại", code="no_token")
        fields = {"fields": "id,name,access_token,picture{url}", "limit": 100, "access_token": token}
        pages = {str(p["id"]): p for p in self._collection(f"{graph}/me/accounts", dict(fields)) if p.get("id")}
        try:
            businesses = self._collection(f"{graph}/me/businesses", {"fields": "id", "limit": 100, "access_token": token})
        except base.PlatformError:
            businesses = []        # chưa cấp business_management: /me/accounts vẫn đủ dùng
        for biz in businesses:
            for edge in ("owned_pages", "client_pages"):
                try:
                    for p in self._collection(f"{graph}/{biz['id']}/{edge}", dict(fields)):
                        if p.get("id") and p.get("access_token"):
                            pages.setdefault(str(p["id"]), p)
                except base.PlatformError:
                    continue
        auth.secret["pages"] = {pid: p["access_token"] for pid, p in pages.items() if p.get("access_token")}
        auth.save(auth.secret)
        return [base.ChannelInfo(self.platform, pid, p.get("name", "Facebook Page"),
                                 avatar_url=((p.get("picture") or {}).get("data") or {}).get("url", ""))
                for pid, p in pages.items()]

    # ── Đăng ──
    def _page_token(self, channel: dict, auth: base.Auth) -> str:
        token = (auth.secret.get("pages") or {}).get(channel["external_id"])
        if not token:
            raise base.PlatformError(f"Không còn quyền đăng lên Page '{channel['name']}' — vào Kết nối bấm Làm mới "
                                     "hoặc kết nối Facebook lại", code="no_page_token")
        return token

    def publish(self, channel: dict, req: base.PostRequest, auth: base.Auth) -> base.PostResult:
        base.check_capability(self, req)
        token, page_id, graph = self._page_token(channel, auth), channel["external_id"], self._graph(auth.app)
        if req.kind in ("text", "image"):
            if not req.caption.strip(): raise ValueError("Bài viết đang trống")
            if req.kind == "image":
                path = Path(req.media_path)
                with path.open("rb") as fh:
                    done = json_response(httpx.post(f"{graph}/{page_id}/photos", data={
                        "access_token": token, "caption": req.caption, "published": "true"},
                        files={"source": (path.name, fh, "image/jpeg")}, timeout=120), "Facebook đăng ảnh")
                post_id = done.get("post_id") or done.get("id")
            else:
                data = {"access_token": token, "message": req.caption}
                if req.link: data["link"] = req.link
                post_id = json_response(httpx.post(f"{graph}/{page_id}/feed", data=data, timeout=60), "Facebook đăng bài").get("id")
            if not post_id: raise base.PlatformError("Facebook không trả về mã bài viết")
            return base.PostResult(str(post_id), url=f"https://www.facebook.com/{post_id}")
        return self._video(graph, page_id, token, req)

    def _video(self, graph: str, page_id: str, token: str, req: base.PostRequest) -> base.PostResult:
        path = Path(req.media_path)
        info = probe.probe(path)
        if info.duration < 4: raise ValueError("Video Facebook cần dài ít nhất 4 giây")
        title = meta_title(req.title or req.caption)
        if info.duration > 60 or not info.vertical:
            # Video dài / ngang: Page Videos (Facebook vẫn gom vào trải nghiệm Reels)
            with path.open("rb") as fh:
                payload = json_response(httpx.post(f"{graph}/{page_id}/videos", data={
                    "access_token": token, "title": title, "description": req.caption},
                    files={"source": (path.name, fh, "video/mp4")}, timeout=600), "Facebook video")
            video_id = str(payload.get("id", ""))
            if not video_id: raise base.PlatformError("Facebook không trả về mã video")
            return base.PostResult(video_id, url=f"https://www.facebook.com/{video_id}", status="processing",
                                   note=self._video_status(graph, token, video_id))
        endpoint = f"{graph}/{page_id}/video_reels"
        started = json_response(httpx.post(endpoint, params={"access_token": token, "upload_phase": "start"}, timeout=30),
                                "Facebook Reels khởi tạo")
        video_id = started.get("video_id")
        if not video_id: raise base.PlatformError("Facebook không khởi tạo được Reels")
        version = graph.rsplit("/", 1)[1]
        upload_url = started.get("upload_url") or f"https://rupload.facebook.com/video-upload/{version}/{video_id}"
        binary = path.read_bytes()
        uploaded = json_response(httpx.post(upload_url, headers={
            "Authorization": f"OAuth {token}", "offset": "0", "file_size": str(len(binary)),
            "Content-Type": "application/octet-stream"}, content=binary, timeout=300), "Facebook Reels tải lên")
        if uploaded.get("success") is not True: raise base.PlatformError("Facebook báo tải video lên thất bại")
        done = json_response(httpx.post(endpoint, params={
            "access_token": token, "upload_phase": "finish", "video_id": video_id, "video_state": "PUBLISHED",
            "title": title, "description": req.caption}, timeout=60), "Facebook Reels xuất bản")
        return base.PostResult(str(done.get("post_id") or video_id), url=f"https://www.facebook.com/reel/{video_id}",
                               status="processing", note=self._video_status(graph, token, video_id))

    @staticmethod
    def _video_status(graph: str, token: str, video_id: str) -> str:
        """Đọc trạng thái theo video_id; lỗi đọc trạng thái KHÔNG được làm hỏng lần đăng (bài học ClipForge)."""
        try:
            st = json_response(httpx.get(f"{graph}/{video_id}", params={"fields": "status", "access_token": token},
                                         timeout=30), "Facebook trạng thái").get("status", {})
            return str(st.get("video_status") or (st.get("processing_phase") or {}).get("status") or "Đang xử lý")
        except (base.PlatformError, httpx.HTTPError):
            return "Đã gửi (chưa đọc được trạng thái)"

    def fetch_metrics(self, channel: dict, auth: base.Auth, since: str) -> list[dict]:
        return []                  # Giai đoạn 5


ADAPTER = base.register(FacebookAdapter())
