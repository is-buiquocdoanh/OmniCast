"""Bài đăng: tạo từ nội dung theo kênh, duyệt tay/tự duyệt, lịch, đăng, lỗi + thử lại, TikTok xác nhận, bộ lập lịch."""
import os
from datetime import datetime, timedelta

import pytest

from omnicast.automation import scheduler
from omnicast.brands import service as brands
from omnicast.channels import service as channels
from omnicast.content import article, variants
from omnicast.platforms import base
from omnicast.platforms.mock import ADAPTER as MOCK
from omnicast.publishing import service
from omnicast.storage import db


def now():
    return datetime.now().astimezone()


def iso(dt):
    return dt.isoformat(timespec="seconds")


@pytest.fixture
def setup():
    brand = brands.create_brand("Atlas Robotics", niche="Robotics")
    c1 = channels.upsert_channel(base.ChannelInfo("mock", "m1", "Page A"), brand_id=brand["id"])
    c2 = channels.upsert_channel(base.ChannelInfo("mock", "m2", "Page B"), brand_id=brand["id"])
    content = variants.generate(article.write(brand["id"], "LiDAR")["id"], ["facebook", "youtube", "tiktok"])
    return brand, c1, c2, content


def test_create_posts_manual_brand_goes_to_review_with_distinct_slots(setup):
    brand, c1, c2, content = setup
    posts = service.create_from_content(content["id"], [c1["id"], c2["id"], c1["id"]])
    assert len(posts) == 2 and {p["status"] for p in posts} == {"pending_review"}
    assert posts[0]["caption"] == content["meta"]["variants"]["facebook"]["text"]        # caption từ biến thể
    assert all(service.parse_time(p["scheduled_at"]) > now() for p in posts)
    more = service.create_from_content(content["id"], [c1["id"]])                         # khung giờ kế tiếp, không trùng
    assert more[0]["scheduled_at"] != posts[0]["scheduled_at"]


def test_auto_brand_is_scheduled_and_bad_channels_rejected(setup):
    brand, c1, _, content = setup
    brands.update_brand(brand["id"], {"approval": "auto"})
    assert service.create_from_content(content["id"], [c1["id"]])[0]["status"] == "scheduled"
    other = brands.create_brand("Khác")
    foreign = channels.upsert_channel(base.ChannelInfo("mock", "x9", "Page lạ"), brand_id=other["id"])
    with pytest.raises(ValueError, match="không thuộc"):
        service.create_from_content(content["id"], [foreign["id"]])
    yt = channels.upsert_channel(base.ChannelInfo("youtube_channel", "UC1", "Atlas TV"), brand_id=brand["id"], connection_id=None)
    with pytest.raises(ValueError, match="không nhận bài viết chữ"):
        service.create_from_content(content["id"], [yt["id"]])
    with pytest.raises(ValueError, match="ít nhất"):
        service.create_from_content(content["id"], [])
    with pytest.raises(ValueError, match="múi giờ"):
        service.create_from_content(content["id"], [c1["id"]], "2027-01-01T08:00:00")


def test_review_flow_and_editing_rules(setup):
    _, c1, _, content = setup
    p = service.create_from_content(content["id"], [c1["id"]])[0]
    p = service.update(p["id"], {"caption": "Sửa tay", "options": {"confirmed": True, "x": 1}})
    assert p["caption"] == "Sửa tay" and "confirmed" not in p["options"]                 # xác nhận không được lưu sẵn
    with pytest.raises(ValueError, match="Không sửa được"):
        service.update(p["id"], {"status": "published"})
    with pytest.raises(ValueError, match="chưa được duyệt"):
        service.publish_now(p["id"])
    p = service.approve(p["id"], iso(now() + timedelta(hours=2)))
    assert p["status"] == "scheduled"
    assert service.unapprove(p["id"])["status"] == "pending_review"
    with pytest.raises(ValueError, match="Không thể chuyển"):
        service.transition(p["id"], "published")


def test_run_due_publishes_only_due_posts_and_records_attempts(setup):
    _, c1, c2, content = setup
    due, later = service.create_from_content(content["id"], [c1["id"], c2["id"]])
    service.approve(due["id"], iso(now() - timedelta(minutes=1)))
    service.approve(later["id"], iso(now() + timedelta(hours=1)))
    assert service.run_due() == 1
    done = service.get(due["id"])
    assert done["status"] == "published" and done["external_post_id"].startswith("mock-") and done["published_at"]
    assert service.get(later["id"])["status"] == "scheduled"
    assert MOCK.published[-1][0]["name"] == "Page A" and MOCK.published[-1][1].caption == due["caption"]
    assert service.attempts(due["id"])[0]["ok"] == 1
    with pytest.raises(ValueError):
        service.update(due["id"], {"caption": "x"})                                       # đã đăng: khoá


def test_failure_then_retry(setup):
    _, c1, _, content = setup
    p = service.approve(service.create_from_content(content["id"], [c1["id"]])[0]["id"], iso(now() - timedelta(seconds=5)))
    MOCK.fail_next = "Facebook: HTTP 500 — lỗi máy chủ"
    assert service.run_due() == 0
    failed = service.get(p["id"])
    assert failed["status"] == "failed" and "lỗi máy chủ" in failed["error"] and failed["attempts"] == 1
    assert service.run_due() == 0                                                         # bài lỗi không tự đăng lại
    retried = service.publish_now(p["id"])
    assert retried["status"] == "published" and retried["attempts"] == 2 and retried["error"] == ""
    assert [a["ok"] for a in service.attempts(p["id"])] == [1, 0]


def test_tiktok_direct_never_auto_and_needs_confirm(setup, monkeypatch):
    brand, *_ = setup
    tt = channels.upsert_channel(base.ChannelInfo("tiktok_account", "open1", "TikTok Atlas"), brand_id=brand["id"])
    channels.update_settings(tt["id"], {"tiktok_mode": "direct"})
    # Nội dung video (GĐ3 mới tạo thật) — tạo thẳng trong CSDL
    from omnicast.content import store
    video = store.create(brand["id"], "video", "Video LiDAR", "Mô tả", meta={"variants": {}})
    with db.connect() as conn:
        conn.execute("UPDATE contents SET media_path = 'output:v.mp4' WHERE id = ?", (video["id"],))
    monkeypatch.setattr(service, "check_channel", lambda ch, kind: "")                     # kênh test không có kết nối
    p = service.approve(service.create_from_content(video["id"], [tt["id"]])[0]["id"], iso(now() - timedelta(minutes=1)))
    assert p["needs_confirm"] and p["options"] == {"mode": "direct"}
    assert service.due() == [] and service.run_due() == 0                                 # không bao giờ tự đăng
    with pytest.raises(ValueError, match="xác nhận"):
        service.publish_now(p["id"])
    sent = {}

    def fake_publish(channel, req, auth):
        sent.update(req.options, media=req.media_path)
        return base.PostResult("direct1", status="processing")
    monkeypatch.setattr(base.get_adapter("tiktok_account"), "publish", fake_publish)
    monkeypatch.setattr(service.connections, "auth_for_channel", lambda ch: base.Auth({}, {}))
    assert service.publish_now(p["id"], {"privacy": "SELF_ONLY"})["status"] == "published"
    assert sent["confirmed"] is True and sent["privacy"] == "SELF_ONLY" and sent["media"].endswith("output/v.mp4")


def test_token_error_marks_connection(setup, client):
    brand, *_ , content = setup
    conn = client.post("/api/connections/mock").json()
    ch = conn["channels"][0]
    client.patch(f"/api/channels/{ch['id']}", json={"brand_id": brand["id"]})
    p = service.create_from_content(content["id"], [ch["id"]])[0]
    service.approve(p["id"])
    orig = MOCK.publish

    def expired(*a, **k):
        raise base.PlatformError("Phiên hết hạn — kết nối lại", code="expired")
    MOCK.publish = expired
    try:
        assert service.publish_now(p["id"])["status"] == "failed"
    finally:
        MOCK.publish = orig
    assert client.get("/api/dashboard").json()["connections_error"][0]["note"] == "Phiên hết hạn — kết nối lại"


def test_recover_stuck(setup):
    _, c1, _, content = setup
    p = service.approve(service.create_from_content(content["id"], [c1["id"]])[0]["id"])
    service.claim(p["id"])
    assert service.recover_stuck() == 1
    assert service.get(p["id"])["status"] == "failed" and "khởi động lại" in service.get(p["id"])["error"]


def test_list_by_time_range_across_timezones(setup):
    _, c1, c2, content = setup
    a, b = service.create_from_content(content["id"], [c1["id"], c2["id"]], "2027-03-01T08:00:00+07:00")
    service.update(b["id"], {"scheduled_at": "2027-03-02T01:30:00+00:00"})               # = 08:30 ngày 2 giờ VN
    got = service.list_posts(start="2027-03-02T00:00:00+07:00", end="2027-03-03T00:00:00+07:00")
    assert [p["id"] for p in got] == [b["id"]]


def test_api_full_flow(client):
    brand = client.post("/api/brands", json={"name": "Bếp nhà Mai"}).json()
    conn = client.post("/api/connections/mock").json()
    for ch in conn["channels"]:
        client.patch(f"/api/channels/{ch['id']}", json={"brand_id": brand["id"]})
    cid = client.post("/api/contents/article", json={"brand_id": brand["id"], "topic": "Canh chua"}).json()["job"]["result"]["content_id"]
    targets = client.get(f"/api/contents/{cid}/targets").json()["items"]
    assert [t["ok"] for t in targets] == [True, True] and targets[0]["next_slot"]
    posts = client.post(f"/api/contents/{cid}/posts", json={"channel_ids": [t["id"] for t in targets]}).json()["items"]
    assert client.get("/api/dashboard").json()["posts"]["pending_review"] == 2
    # Đăng ngay bài chờ duyệt: tự duyệt rồi đăng
    r = client.post(f"/api/posts/{posts[0]['id']}/publish", json={}).json()
    assert r["status"] == "published"
    detail = client.get(f"/api/posts/{posts[0]['id']}").json()
    assert detail["attempts"][0]["ok"] == 1 and detail["brand_name"] == "Bếp nhà Mai"
    assert client.post(f"/api/posts/{posts[1]['id']}/approve", json={"scheduled_at": "sai"}).status_code == 400
    assert client.post(f"/api/posts/{posts[1]['id']}/approve", json={}).json()["status"] == "scheduled"
    assert client.get("/api/posts", params={"status": "scheduled,published"}).json()["items"].__len__() == 2
    assert client.delete(f"/api/posts/{posts[1]['id']}").json() == {"ok": True}
    assert client.delete(f"/api/brands/{brand['id']}").status_code == 200                # xoá brand → bài theo


def test_scheduler_tick_and_single_instance_lock(setup, tmp_path):
    _, c1, _, content = setup
    p = service.approve(service.create_from_content(content["id"], [c1["id"]])[0]["id"], iso(now() - timedelta(seconds=1)))
    assert scheduler.tick() == 1 and service.get(p["id"])["status"] == "published"
    assert scheduler.state["last_error"] is None and scheduler.state["last_tick"]
    if os.name == "nt":
        return
    import fcntl

    from omnicast import config
    other = open(config.DATA_DIR / "scheduler.lock", "a+")                                 # "server khác" giữ khoá
    fcntl.flock(other, fcntl.LOCK_EX | fcntl.LOCK_NB)
    try:
        assert scheduler.start() is False and scheduler.state["blocked"] is True
    finally:
        other.close()
    assert scheduler.start() is True
    scheduler.stop()


def test_published_post_moves_to_real_publish_time(setup):
    _, c1, _, content = setup
    p = service.approve(service.create_from_content(content["id"], [c1["id"]], iso(now() + timedelta(days=2)))[0]["id"])
    done = service.publish_now(p["id"])
    assert done["scheduled_at"] == done["published_at"] and service.parse_time(done["scheduled_at"]) <= now()
    assert done["result_note"] == ""                                     # không còn chữ "published" tiếng Anh
