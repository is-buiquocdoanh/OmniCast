"""Adapter nền tảng: OAuth nhiều tài khoản, đăng bài/video, lỗi rõ ràng, quy định TikTok — mọi HTTP đều giả lập."""
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlparse

import httpx
import pytest

from omnicast.channels import service as channels
from omnicast.media import probe
from omnicast.platforms import base, connections, facebook, tiktok, youtube
from omnicast.platforms.mock import ADAPTER as MOCK
from omnicast.storage import secrets

GRAPH = "graph.facebook.com/v26.0"


def test_registry_and_capabilities():
    assert set(base.REGISTRY) == {"facebook_page", "youtube_channel", "tiktok_account", "mock"}
    assert all(isinstance(a, base.PlatformAdapter) for a in base.REGISTRY.values())
    with pytest.raises(base.PlatformError, match="không nhận bài viết chữ"):
        base.get_adapter("youtube_channel").publish({}, base.PostRequest(kind="text", caption="x"), base.Auth({}, {}))
    with pytest.raises(base.PlatformError):
        base.get_adapter("myspace")
    r = MOCK.publish({"external_id": "m"}, base.PostRequest(kind="text", caption="Xin chào"), base.Auth({}, {}))
    assert r.external_post_id.startswith("mock-") and MOCK.published[-1][1].caption == "Xin chào"


# ── Facebook ────────────────────────────────────────────────────────────────
def _facebook_login(net, client, pages):
    client.put("/api/connections/apps", json={"facebook": {"app_id": "123", "app_secret": "bimat-fb"}})
    url = client.post("/api/connections/facebook/start").json()["url"]
    q = parse_qs(urlparse(url).query)
    assert q["redirect_uri"] == ["http://localhost:7870/api/oauth/facebook/callback"]
    assert "pages_manage_posts" in q["scope"][0]
    net.on("GET", f"{GRAPH}/oauth/access_token", lambda m, u, kw: httpx.Response(200, json={
        "access_token": "long-user" if kw["params"].get("grant_type") else "short-user"}))
    net.on("GET", f"{GRAPH}/me?", {"id": "u1", "name": "Doanh"}).on("GET", f"{GRAPH}/me", {"id": "u1", "name": "Doanh"})
    net.on("GET", f"{GRAPH}/me/accounts", {"data": pages[:1], "paging": {"next": f"https://{GRAPH}/me/accounts?page=2"}})
    net.on("GET", f"{GRAPH}/me/accounts?page=2", {"data": pages[1:]})
    net.on("GET", f"{GRAPH}/me/businesses", (403, {"error": {"message": "thiếu business_management"}}))
    return client.get("/api/oauth/facebook/callback", params={"state": q["state"][0], "code": "abc"})


def test_facebook_one_login_many_pages(net, client):
    pages = [{"id": "p1", "name": "Atlas Robotics", "access_token": "tok-p1"},
             {"id": "p2", "name": "Bếp nhà Mai", "access_token": "tok-p2"}]
    r = _facebook_login(net, client, pages)
    assert r.status_code == 200 and "Atlas Robotics" in r.text and "Bếp nhà Mai" in r.text
    listed = client.get("/api/connections").json()
    assert "bimat-fb" not in str(listed) and "tok-p1" not in str(listed)              # không lộ secret/token
    assert listed["apps"]["facebook"]["public"] == {"app_id": "123", "graph_version": ""}
    conn = listed["items"][0]
    assert conn["account_name"] == "Doanh" and [c["name"] for c in conn["channels"]] == ["Atlas Robotics", "Bếp nhà Mai"]
    assert secrets.get(f"connection:{conn['id']}")["pages"] == {"p1": "tok-p1", "p2": "tok-p2"}
    # Kết nối lại cùng tài khoản: không tạo kết nối/kênh trùng
    _facebook_login(net, client, pages)
    assert len(client.get("/api/connections").json()["items"]) == 1 and len(channels.list_channels()) == 2


def test_oauth_bad_state_and_user_cancel(client):
    r = client.get("/api/oauth/facebook/callback", params={"state": "gia", "code": "x"})
    assert r.status_code == 400 and "hết hạn" in r.text
    r = client.get("/api/oauth/tiktok/callback", params={"error": "access_denied", "error_description": "Người dùng huỷ"})
    assert r.status_code == 400 and "Người dùng huỷ" in r.text
    assert client.post("/api/connections/youtube/start").status_code == 400               # chưa nhập client id


def _fb_channel(net, client):
    _facebook_login(net, client, [{"id": "p1", "name": "Atlas", "access_token": "tok-p1"}])
    ch = channels.list_channels()[0]
    return ch, connections.auth_for_channel(ch)


def test_facebook_text_post_uses_page_token_and_explains_errors(net, client):
    ch, auth = _fb_channel(net, client)
    net.on("POST", f"{GRAPH}/p1/feed", {"id": "p1_99"})
    r = facebook.ADAPTER.publish(ch, base.PostRequest("text", caption="Xin chào", link="https://x.vn"), auth)
    assert r.external_post_id == "p1_99" and r.url.endswith("p1_99")
    sent = net.called("POST", "/p1/feed")[0]["data"]
    assert sent == {"access_token": "tok-p1", "message": "Xin chào", "link": "https://x.vn"}
    net.on("POST", f"{GRAPH}/p1/feed", (400, {"error": {"message": "Invalid parameter", "code": 100,
                                                        "error_subcode": 1363047, "fbtrace_id": "AbC"}}))
    with pytest.raises(base.PlatformError, match="Invalid parameter.*fbtrace_id=AbC"):
        facebook.ADAPTER.publish(ch, base.PostRequest("text", caption="x"), auth)
    with pytest.raises(base.PlatformError, match="Không còn quyền"):
        facebook.ADAPTER.publish({**ch, "external_id": "p9"}, base.PostRequest("text", caption="x"), auth)


def test_facebook_reel_vs_long_video(net, client, tmp_path, monkeypatch):
    ch, auth = _fb_channel(net, client)
    video = tmp_path / "v.mp4"; video.write_bytes(b"\0" * 2048)
    net.on("POST", "/p1/video_reels", lambda m, u, kw: httpx.Response(200, json=(
        {"video_id": "v1", "upload_url": "https://rupload.facebook.com/up/v1"} if kw["params"]["upload_phase"] == "start"
        else {"success": True, "post_id": "reel1"}), request=httpx.Request(m, u)))
    net.on("POST", "rupload.facebook.com/up/v1", {"success": True})
    net.on("GET", f"{GRAPH}/v1", (500, {}))                         # đọc trạng thái lỗi không làm hỏng lần đăng
    monkeypatch.setattr(probe, "probe", lambda p: probe.VideoInfo(30, 1080, 1920))
    r = facebook.ADAPTER.publish(ch, base.PostRequest("video", caption="Reel #robot\nmô tả", media_path=str(video)), auth)
    assert r.external_post_id == "reel1" and "chưa đọc được" in r.note
    finish = [kw for kw in net.called("POST", "/video_reels") if kw["params"]["upload_phase"] == "finish"][0]
    assert finish["params"]["title"] == "Reel"                      # meta_title bỏ hashtag, chỉ dòng đầu
    monkeypatch.setattr(probe, "probe", lambda p: probe.VideoInfo(300, 1920, 1080))
    net.on("POST", f"{GRAPH}/p1/videos", {"id": "long1"}).on("GET", f"{GRAPH}/long1", {"status": {"video_status": "ready"}})
    r = facebook.ADAPTER.publish(ch, base.PostRequest("video", caption="Dài", media_path=str(video)), auth)
    assert r.external_post_id == "long1" and r.note == "ready"


def test_meta_title():
    assert facebook.meta_title("🤖 LiDAR là gì? #robot https://x.vn\nchi tiết") == "🤖 LiDAR là gì?"
    assert len(facebook.meta_title("chữ " * 100)) <= 100


# ── YouTube ─────────────────────────────────────────────────────────────────
def _yt_auth(saved, **secret):
    return base.Auth(app={"client_id": "cid", "client_secret": "cs"},
                     secret={"access_token": "at", "refresh_token": "rt", "expires_in": 3600, "saved_at": 9e12, **secret},
                     save=saved.append)


def test_youtube_connect_requires_refresh_token(net):
    net.on("POST", "oauth2.googleapis.com/token", {"access_token": "at"})
    with pytest.raises(base.PlatformError, match="refresh token"):
        youtube.ADAPTER.oauth_callback({"client_id": "c", "client_secret": "s"}, "code", "http://localhost/cb", {})
    net.on("POST", "oauth2.googleapis.com/token", {"access_token": "at", "refresh_token": "rt", "expires_in": 3600})
    net.on("GET", "youtube/v3/channels", {"items": [{"id": "UC1", "snippet": {"title": "Atlas TV", "customUrl": "@atlas"}}]})
    r = youtube.ADAPTER.oauth_callback({"client_id": "c", "client_secret": "s"}, "code", "http://localhost/cb", {})
    assert r.external_id == "UC1" and r.channels[0].handle == "@atlas" and r.secret["refresh_token"] == "rt"


def test_youtube_upload_resumable_quota_and_privacy(net, tmp_path, monkeypatch):
    video = tmp_path / "v.mp4"; video.write_bytes(b"\1" * 1000)
    ch = {"external_id": "UC1", "name": "Atlas TV"}
    with pytest.raises(ValueError, match="quyền riêng tư"):
        youtube.ADAPTER.publish(ch, base.PostRequest("video", media_path=str(video)), _yt_auth([]))
    net.on("POST", "upload/youtube/v3/videos", (200, {}, {"location": "https://upload.example/session1"}))
    answers = iter([httpx.Response(503), httpx.Response(308, headers={"range": "bytes=0-499"}),
                    httpx.Response(200, json={"id": "vid1", "status": {"privacyStatus": "private"}})])
    net.on("PUT", "upload.example/session1", lambda m, u, kw: next(answers))
    monkeypatch.setattr(youtube.time, "sleep", lambda s: None)
    r = youtube.ADAPTER.publish(ch, base.PostRequest("video", title="T<b>", caption="Mô tả", media_path=str(video),
                                                     options={"privacy": "private"}), _yt_auth([]))
    assert r.external_post_id == "vid1" and r.url.endswith("vid1")
    puts = net.called("PUT", "session1")
    assert puts[1]["headers"]["Content-Range"] == "bytes */1000"           # sau lỗi 503: hỏi đã nhận tới đâu
    assert puts[2]["headers"]["Content-Range"] == "bytes 500-999/1000"     # gửi tiếp từ byte 500
    body = net.called("POST", "upload/youtube/v3/videos")[0]["json"]
    assert body["snippet"]["title"] == "Tb" and body["status"]["privacyStatus"] == "private"
    assert youtube.quota_used() == 1600
    with pytest.raises(base.PlatformError, match="hạn mức"):
        youtube.ADAPTER.publish(ch, base.PostRequest("video", media_path=str(video), options={"privacy": "private"}),
                                base.Auth(app={"daily_quota": "3000"}, secret={"refresh_token": "rt"}))


def test_youtube_token_refresh_and_invalid_grant(net):
    saved = []
    net.on("POST", "oauth2.googleapis.com/token", {"access_token": "moi", "expires_in": 3600})
    auth = _yt_auth(saved, saved_at=0)
    assert youtube.ADAPTER._token(auth) == "moi"
    assert saved[0]["access_token"] == "moi" and saved[0]["refresh_token"] == "rt"     # giữ refresh token cũ
    net.on("POST", "oauth2.googleapis.com/token", (400, {"error": "invalid_grant"}))
    with pytest.raises(base.PlatformError, match="In production"):
        youtube.ADAPTER._token(_yt_auth([], saved_at=0))


# ── TikTok ──────────────────────────────────────────────────────────────────
def test_tiktok_chunk_plan():
    mb = 1024 * 1024
    assert tiktok.chunk_plan(3 * mb) == (3 * mb, 1)
    assert tiktok.chunk_plan(130 * mb) == (64 * mb, 2)                     # khúc cuối gánh phần dư
    with pytest.raises(ValueError):
        tiktok.chunk_plan(0)


@pytest.fixture
def tt(net, tmp_path):
    video = tmp_path / "v.mp4"; video.write_bytes(b"\2" * 1000)
    net.on("POST", "publish/inbox/video/init", {"data": {"upload_url": "https://up.tiktok/1", "publish_id": "inbox1"},
                                                "error": {"code": "ok"}})
    net.on("POST", "publish/video/init", {"data": {"upload_url": "https://up.tiktok/2", "publish_id": "direct1"},
                                          "error": {"code": "ok"}})
    net.on("PUT", "up.tiktok", {})
    net.on("POST", "creator_info/query", {"data": {"privacy_level_options": ["SELF_ONLY", "PUBLIC_TO_EVERYONE"],
                                                   "max_video_post_duration_sec": 0}, "error": {"code": "ok"}})
    auth = base.Auth(app={"client_key": "k"}, secret={"access_token": "at", "expires_in": 86400, "saved_at": 9e12})
    return video, auth


def test_tiktok_inbox_is_default(tt, net):
    video, auth = tt
    r = tiktok.ADAPTER.publish({}, base.PostRequest("video", caption="c", media_path=str(video)), auth)
    assert r.status == "inbox" and r.external_post_id == "inbox1" and "hộp nháp" in r.note
    assert net.called("PUT", "up.tiktok/1")[0]["headers"]["Content-Range"] == "bytes 0-999/1000"


def test_tiktok_direct_rules(tt):
    video, auth = tt
    req = lambda **o: base.PostRequest("video", caption="c", media_path=str(video), options={"mode": "direct", **o})
    with pytest.raises(ValueError, match="xác nhận"):
        tiktok.ADAPTER.publish({}, req(privacy="SELF_ONLY"), auth)                     # chưa xác nhận
    with pytest.raises(ValueError, match="tự chọn"):
        tiktok.ADAPTER.publish({}, req(confirmed=True), auth)                          # không chọn sẵn quyền riêng tư
    with pytest.raises(ValueError, match="SELF_ONLY"):
        tiktok.ADAPTER.publish({}, req(confirmed=True, privacy="PUBLIC_TO_EVERYONE"), auth)   # app chưa audit
    assert tiktok.ADAPTER.publish({}, req(confirmed=True, privacy="SELF_ONLY"), auth).external_post_id == "direct1"
    auth.app["audited"] = "1"
    assert tiktok.ADAPTER.publish({}, req(confirmed=True, privacy="PUBLIC_TO_EVERYONE"), auth).status == "processing"


def test_tiktok_error_hint(net):
    from omnicast.platforms.http import json_response
    r = httpx.Response(403, json={"error": {"code": "unaudited_client_can_only_post_to_private_accounts", "message": "x"}},
                       request=httpx.Request("POST", "https://x"))
    with pytest.raises(base.PlatformError, match="RIÊNG TƯ"):
        json_response(r, "TikTok")


def test_mock_connection_and_refresh(client):
    conn = client.post("/api/connections/mock").json()
    assert [c["name"] for c in conn["channels"]] == ["Kênh thử 1", "Kênh thử 2"]
    assert client.post(f"/api/connections/{conn['id']}/refresh").json()["status"] == "ok"
    client.delete(f"/api/connections/{conn['id']}")
    assert client.get("/api/connections").json()["items"] == [] and len(channels.list_channels()) == 2   # kênh vẫn giữ
    assert secrets.get(f"connection:{conn['id']}") is None


def test_channel_settings_validation(client):
    ch = client.post("/api/channels/mock", json={"name": "K"}).json()
    r = client.patch(f"/api/channels/{ch['id']}", json={"settings": {"post_times": ["7:05", "19:30", "19:30"], "x": 1}})
    assert r.json()["settings"] == {"post_times": ["07:05", "19:30"]}
    assert client.patch(f"/api/channels/{ch['id']}", json={"settings": {"post_times": ["25:00"]}}).status_code == 400
    assert client.patch(f"/api/channels/{ch['id']}", json={"settings": {"tiktok_mode": "auto"}}).status_code == 400


def test_quota_day_is_pacific():
    assert youtube.quota_day() == (datetime.now(timezone.utc) - timedelta(hours=8)).date().isoformat()


def test_save_apps_blank_secret_kept_but_other_fields_cleared(client):
    client.put("/api/connections/apps", json={"tiktok": {"client_key": "k", "client_secret": "s", "audited": "1", "la": "x"}})
    client.put("/api/connections/apps", json={"tiktok": {"client_key": "k2", "client_secret": "", "audited": ""}})
    assert connections.app("tiktok") == {"client_key": "k2", "client_secret": "s", "audited": ""}
