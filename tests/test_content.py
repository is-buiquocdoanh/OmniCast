"""Giai đoạn 1: hồ sơ thương hiệu → prompt, ngân hàng ý tưởng, viết bài, biến thể theo nền tảng (AI giả lập)."""
import pytest

from omnicast.ai import providers
from omnicast.brands import service as brands
from omnicast.channels import service as channels
from omnicast.content import article, ideas, prompts, store, variants
from omnicast.platforms import base


@pytest.fixture
def two_brands():
    robot = brands.create_brand("Atlas Robotics", niche="Robotics & nhúng", profile={
        "audience": "Kỹ sư trẻ", "tone": "Kỹ thuật, chính xác", "topics": ["ROS 2", "LiDAR"],
        "banned_words": ["siêu rẻ"], "default_hashtags": "#robotics, atlas", "style_samples": ["Bài mẫu robot 🤖"]})
    food = brands.create_brand("Bếp nhà Mai", niche="Nấu ăn gia đình", profile={
        "audience": "Nội trợ bận rộn", "tone": "Ấm áp, gần gũi", "topics": ["Món 15 phút"]})
    return robot, food


@pytest.fixture
def spy(monkeypatch):
    """Ghi lại prompt gửi AI (vẫn trả kết quả giả lập)."""
    calls = []
    real = providers.complete

    def fake(prompt, system="", **kw):
        calls.append({"prompt": prompt, "system": system, **kw})
        return real(prompt, system, **kw)
    monkeypatch.setattr(providers, "complete", fake)
    return calls


def test_brand_context_contains_profile(two_brands):
    robot, food = two_brands
    ctx = prompts.brand_context(robot)
    for part in ("Thương hiệu: Atlas Robotics", "Kỹ sư trẻ", "Kỹ thuật, chính xác", "ROS 2; LiDAR", "siêu rẻ",
                 "#robotics #atlas", "Bài mẫu robot"):
        assert part in ctx
    assert "Atlas" not in prompts.brand_context(food) and "Nội trợ bận rộn" in prompts.brand_context(food)


def test_hashtags_normalized():
    assert prompts.hashtags(["robot", "#Robot", "# ros 2", ""]) == ["#robot", "#ros2"]


def test_ai_choice_priority(two_brands):
    robot, _ = two_brands
    assert prompts.ai_choice(robot).provider == "mock"                                  # mặc định
    robot = brands.update_brand(robot["id"], {"profile": {"ai": {"provider": "ollama", "model": "qwen3:8b"}}})
    assert prompts.ai_choice(robot).provider == "ollama"                                # AI riêng của thương hiệu
    assert prompts.ai_choice(robot, "mock").provider == "mock"                          # chọn trong yêu cầu thắng


def test_ideas_manual_dedupe_per_brand(two_brands):
    robot, food = two_brands
    added = ideas.add(robot["id"], "1. ROS 2 là gì\n- ros2 là gì?\n\nLiDAR 2D vs 3D")
    assert [i["title"] for i in added] == ["ROS 2 là gì", "LiDAR 2D vs 3D"]            # dòng 2 trùng sau chuẩn hoá
    assert len(ideas.add(food["id"], "ROS 2 là gì")) == 1                                # thương hiệu khác: không trùng
    assert ideas.similar(robot["id"], "Hướng dẫn ROS 2 cho người mới")[0]["title"] == "ROS 2 là gì"
    with pytest.raises(ValueError):
        ideas.update(added[1]["id"], {"title": "ROS2 là gì"})


def test_ideas_suggest_uses_brand_context_and_filters(two_brands, spy):
    robot, _ = two_brands
    got = ideas.suggest(robot["id"], count=4, direction="cho sinh viên")
    assert 1 <= len(got) <= 4 and all(i["source"] == "ai" and i["status"] == "new" for i in got)
    p = spy[-1]["prompt"]
    assert "Thương hiệu: Atlas Robotics" in p and "cho sinh viên" in p
    # Lần sau: ý tưởng đã có nằm trong danh sách tránh
    ideas.suggest(robot["id"], count=2)
    assert got[0]["title"] in spy[-1]["prompt"]


def test_ideas_suggest_all_duplicates_raises(two_brands, monkeypatch):
    robot, _ = two_brands
    ideas.add(robot["id"], "ROS 2 là gì")
    monkeypatch.setattr(providers, "complete_json", lambda *a, **k: {"ideas": [{"title": "ROS2 là gì"}]})
    with pytest.raises(ValueError, match="trùng"):
        ideas.suggest(robot["id"])


def test_two_brands_get_their_own_voice(two_brands, spy):
    robot, food = two_brands
    a = article.write(robot["id"], "LiDAR hoạt động thế nào")
    b = article.write(food["id"], "Canh chua 15 phút")
    assert "Kỹ thuật, chính xác" in spy[0]["prompt"] and "Ấm áp, gần gũi" not in spy[0]["prompt"]
    assert "Ấm áp, gần gũi" in spy[1]["prompt"] and "Atlas" not in spy[1]["prompt"]
    assert a["brand_id"] == robot["id"] and "Atlas Robotics" in a["body"]
    assert b["brand_id"] == food["id"] and "Bếp nhà Mai" in b["body"]
    assert a["meta"]["hashtags"][-2:] == ["#robotics", "#atlas"]                         # hashtag thương hiệu luôn kèm
    # bài thứ 2 của cùng thương hiệu nhận danh sách bài gần đây để tránh lặp
    article.write(robot["id"], "ROS 2 Humble")
    assert a["title"] in spy[-1]["prompt"]


def test_article_from_idea_marks_used_and_warns_banned(two_brands, monkeypatch):
    robot, food = two_brands
    idea = ideas.add(robot["id"], [{"title": "Robot hút bụi", "angle": "So với robot công nghiệp"}])[0]
    monkeypatch.setattr(providers, "complete_json", lambda prompt, *a, **k: {
        "title": "Robot hút bụi", "message": "Robot hút bụi siêu rẻ mà vẫn có LiDAR — vì sao làm được? " * 2,
        "hashtags": ["robot"]})
    c = article.write(robot["id"], idea_id=idea["id"])
    assert ideas.get(idea["id"])["status"] == "used" and c["idea_id"] == idea["id"]
    assert c["meta"]["warnings"] and "siêu rẻ" in c["meta"]["warnings"][0]
    with pytest.raises(ValueError, match="không thuộc"):
        article.write(food["id"], idea_id=idea["id"])
    store.delete(c["id"])                                                                # xoá nội dung → ý tưởng mở lại
    assert ideas.get(idea["id"])["status"] == "new"


def test_article_rejects_empty_topic_and_short_answer(two_brands, monkeypatch):
    robot, _ = two_brands
    with pytest.raises(ValueError):
        article.write(robot["id"], "  ")
    monkeypatch.setattr(providers, "complete_json", lambda *a, **k: {"title": "x", "message": "ngắn"})
    with pytest.raises(ValueError, match="quá ngắn"):
        article.write(robot["id"], "Chủ đề")
    assert store.list_contents(robot["id"]) == []


def test_variants_follow_channels_and_limits(two_brands, monkeypatch):
    robot, _ = two_brands
    c = article.write(robot["id"], "LiDAR")
    assert set(variants.generate(c["id"])["meta"]["variants"]) == {"facebook", "youtube", "tiktok"}   # chưa có kênh: cả 3
    channels.upsert_channel(base.ChannelInfo("youtube_channel", "UC1", "Kênh YT"), brand_id=robot["id"])
    assert variants.target_platforms(robot["id"]) == ["youtube"]
    long = "Rất dài " * 2000
    monkeypatch.setattr(providers, "complete_json", lambda *a, **k: {"variants": {
        "youtube": {"title": "T<i>tle " * 40, "description": long, "hashtags": [f"#t{i}" for i in range(30)]},
        "tiktok": {"caption": long, "hashtags": ["a"]}}})
    v = variants.generate(c["id"], ["youtube", "tiktok", "facebook"])["meta"]["variants"]
    assert len(v["youtube"]["title"]) <= 100 and "<" not in v["youtube"]["title"]
    assert len(v["youtube"]["description"].encode()) <= 5000 and len(v["youtube"]["hashtags"]) == 15
    assert len(v["tiktok"]["text"]) <= 2200 and v["tiktok"]["text"].endswith("#a #robotics #atlas")
    assert v["facebook"]["caption"]                                                      # AI bỏ sót → bản cắt ghép
    with pytest.raises(ValueError):
        variants.target_platforms(robot["id"], ["myspace"])


def test_cut_respects_word_boundary():
    assert variants.cut("một hai ba bốn năm", 12) == "một hai ba…"
    assert variants.cut_bytes("ă" * 100, 50).encode().__len__() <= 50


def test_api_flow_article_job_variants_edit(client):
    brand = client.post("/api/brands", json={"name": "Review Công Nghệ", "niche": "Đồ công nghệ"}).json()
    job = client.post("/api/contents/article", json={"brand_id": brand["id"], "topic": "Tai nghe chống ồn"}).json()["job"]
    assert job["status"] == "done", job
    cid = job["result"]["content_id"]
    content = client.get(f"/api/contents/{cid}").json()
    assert set(content["meta"]["variants"]) == {"facebook", "youtube", "tiktok"}
    r = client.patch(f"/api/contents/{cid}", json={"body": "Đã sửa tay", "variants": {
        "tiktok": {"caption": "Ngắn gọn", "hashtags": ["x"]}}})
    assert r.json()["body"] == "Đã sửa tay" and r.json()["meta"]["variants"]["tiktok"]["text"] == "Ngắn gọn\n\n#x"
    fast = client.post(f"/api/contents/{cid}/variants", json={"use_ai": False, "platforms": ["facebook"]}).json()
    assert fast["content"]["meta"]["variants"]["facebook"]["caption"] == "Đã sửa tay"
    assert client.get("/api/contents", params={"brand_id": brand["id"]}).json()["items"][0]["id"] == cid
    assert client.post("/api/contents/article", json={"brand_id": brand["id"]}).status_code == 400


def test_api_ideas_and_failed_job(client, monkeypatch):
    brand = client.post("/api/brands", json={"name": "Bếp"}).json()
    r = client.post(f"/api/brands/{brand['id']}/ideas", json={"lines": "Canh chua\ncanh chua\nGà rang"}).json()
    assert len(r["items"]) == 2 and r["skipped"] == 1
    assert client.get(f"/api/brands/{brand['id']}/ideas/check", params={"title": "Canh chua cá lóc"}).json()["items"]
    job = client.post(f"/api/brands/{brand['id']}/ideas/suggest", json={"count": 3}).json()["job"]
    assert job["status"] == "done" and job["result"]["items"]
    monkeypatch.setattr(providers, "complete_json", lambda *a, **k: (_ for _ in ()).throw(providers.AIError("hết hạn mức")))
    failed = client.post(f"/api/brands/{brand['id']}/ideas/suggest", json={}).json()["job"]
    assert failed["status"] == "failed" and "hết hạn mức" in failed["error"]
    assert client.get(f"/api/jobs/{failed['id']}").json()["status"] == "failed"
    idea_id = r["items"][0]["id"]
    assert client.patch(f"/api/ideas/{idea_id}", json={"status": "discarded"}).json()["status"] == "discarded"
    assert client.delete(f"/api/ideas/{idea_id}").json() == {"ok": True}


def test_interrupted_jobs_marked_failed():
    from omnicast import jobs
    from omnicast.storage import db
    with db.connect() as conn:
        conn.execute("INSERT INTO jobs (kind, status, created_at) VALUES ('x', 'running', ?)", (db.now_iso(),))
    assert jobs.recover_interrupted() == 1
    assert jobs.list_jobs()[0]["status"] == "failed"
