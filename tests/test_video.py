"""Video (Giai đoạn 3): tài sản thương hiệu, lồng tiếng, dựng hình theo thương hiệu, engine builtin/slideshow,
bản 16:9, nhập video, Studio, engine skill. Giọng = MockTTS, AI = giả lập; cần FFmpeg (thiếu thì bỏ qua)."""
import io
import json
import shutil
import subprocess
from pathlib import Path

import pytest
from PIL import Image

from omnicast import config
from omnicast.brands import service as brands
from omnicast.channels import service as channels
from omnicast.content import skill_ctx, store, video_plan
from omnicast.media import assets, dub, edit, produce, render
from omnicast.media import probe as probe_mod
from omnicast.media import tts as core
from omnicast.platforms import base
from omnicast.publishing import service as publishing

needs_ffmpeg = pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="cần FFmpeg")


def png(color=(255, 80, 0), size=(200, 200)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, "PNG")
    return buf.getvalue()


def sine_mp3(path: Path, seconds: float = 3) -> bytes:
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"sine=frequency=440:duration={seconds}",
                    str(path)], check=True)
    return path.read_bytes()


def test_video(path: Path, seconds: float = 2, size: str = "640x360", audio: bool = True) -> Path:
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-i", f"testsrc=size={size}:rate=30:duration={seconds}"]
    if audio:
        cmd += ["-f", "lavfi", "-i", f"sine=frequency=300:duration={seconds}", "-shortest"]
    subprocess.run([*cmd, "-pix_fmt", "yuv420p", str(path)], check=True)
    return path


test_video.__test__ = False   # hàm tạo file, không phải test


@pytest.fixture
def brand():
    return brands.create_brand("Bếp nhà Mai", niche="Nấu ăn", profile={
        "audience": "Nội trợ", "cta": "theo dõi Bếp nhà Mai", "default_hashtags": "#bepnhamai",
        "video": {"engine": "builtin", "duration": 15, "colors": {"bg1": "#3a1a0a", "bg2": "#7a3510", "accent": "#ffb000"}}})


# ── Tài sản thương hiệu ──
def test_assets_save_list_delete_and_reject_bad_names(brand):
    a = assets.save(brand, "logo", "Logo Bếp (mới).PNG", png())
    assert a["name"] == "logo-bep-moi.png" and a["url"].endswith("/logo/logo-bep-moi.png")
    assert assets.save(brand, "logo", "Logo Bếp (mới).png", png())["name"] == "logo-bep-moi-2.png"   # không ghi đè
    assert (config.BRANDS_DIR / brand["slug"] / "assets" / "logo" / "logo-bep-moi.png").is_file()
    with pytest.raises(ValueError, match="chỉ nhận"):
        assets.save(brand, "bgm", "nhac.png", png())
    with pytest.raises(ValueError, match="Loại tài sản"):
        assets.save(brand, "virus", "a.png", png())
    with pytest.raises(LookupError):
        assets.path(brand, "logo", "../../../omnicast.db")
    assert assets.first(brand, "logo", "logo-bep-moi-2.png").name == "logo-bep-moi-2.png"
    assets.delete(brand, "logo", "logo-bep-moi.png")
    assert [x["name"] for x in assets.list_assets(brand)] == ["logo-bep-moi-2.png"]


def test_assets_api(client, brand):
    r = client.post(f"/api/brands/{brand['id']}/assets", data={"kind": "image"}, files={"file": ("mon an.jpg", png(), "image/png")})
    assert r.status_code == 200, r.text
    name = r.json()["name"]
    assert client.get(f"/api/brands/{brand['id']}/assets").json()["items"][0]["kind"] == "image"
    assert client.get(f"/api/brands/{brand['id']}/assets/image/{name}").content[:4] == b"\x89PNG"
    assert client.get(f"/api/brands/{brand['id']}/assets/image/..%2F..%2Fx.png").status_code == 404
    assert client.delete(f"/api/brands/{brand['id']}/assets/image/{name}").json() == {"ok": True}
    opts = client.get("/api/videos/options").json()
    assert {e["id"] for e in opts["engines"]} == {"builtin", "slideshow", "skill"} and opts["skills"] == []


# ── Giọng + lồng tiếng ──
def test_mock_tts_and_dub_track_alignment():
    tts = core.get_tts()
    assert isinstance(tts, core.MockTTS) and core.list_voices()[0][1] == "Giọng mẫu"
    cues = [dub.Cue(1, 0.0, 2.0, "Câu ngắn."), dub.Cue(2, 2.0, 3.0, "Câu này rất dài so với khung một giây của nó luôn"),
            dub.Cue(3, 3.0, 5.0, "Câu cuối.")]
    track, sr, report = dub.build_dub_track(cues, total_duration=6.0, log=lambda m: None)
    assert sr == 24000 and len(track) / sr >= 6.0
    assert report[0]["status"] == "ok"
    assert report[1]["speed"] == 1.4 and report[1]["status"].startswith("tràn")      # tăng tốc tối đa vẫn không vừa
    assert report[2]["status"].startswith("trễ")


def test_clone_voice_saved_to_voices_dir(tmp_path):
    ref = tmp_path / "ref.wav"
    import numpy as np
    import soundfile as sf
    sf.write(str(ref), np.zeros(24000, dtype=np.float32), 24000)
    core.clone_voice("Giọng Mai", str(ref))
    assert (config.VOICES_DIR / "Giọng_Mai.json").is_file()
    assert any(n == "Giọng Mai" for _, n in core.list_voices())
    core.delete_voice("Giọng Mai")
    assert not (config.VOICES_DIR / "Giọng_Mai.json").exists()


# ── Dựng hình ──
@needs_ffmpeg
def test_render_theme_logo_photo_and_thumbnail(tmp_path, brand):
    assets.save(brand, "logo", "logo.png", png((0, 200, 0)))
    theme = produce.theme_for(brand)
    assert theme.accent == (255, 176, 0) and theme.label == "BẾP NHÀ MAI" and theme.logo.name == "logo.png"
    photo = tmp_path / "photo.png"
    photo.write_bytes(png((10, 120, 250), (800, 600)))
    scenes = [{"start": 0, "end": 1.5, "visual_type": "heart", "visual_title": "Món ngon", "visual_body": "Dễ làm"},
              {"start": 1.5, "end": 3, "visual_title": "Ảnh thật", "image": str(photo)},
              {"start": 3, "end": 4, "visual_type": "không-có", "visual_title": "Lạ"}]
    out = tmp_path / "v.mp4"
    render.render(scenes, 4.0, out, theme)
    info = probe_mod.probe(out)
    assert (info.width, info.height) == (720, 1280) and 3.8 <= info.duration <= 4.2
    thumb = render.thumbnail("Cá kho tộ chuẩn vị miền Tây — bí quyết nước màu", tmp_path / "t.jpg", theme, (1280, 720))
    with Image.open(thumb) as im:
        assert im.size == (1280, 720)


@needs_ffmpeg
def test_reframe_and_concat(tmp_path):
    src = test_video(tmp_path / "dọc.mp4", 2, "360x640")
    wide = edit.reframe(src, tmp_path / "ngang.mp4", "16:9", "blur")
    i = probe_mod.probe(wide)
    assert (i.width, i.height) == (1920, 1080)
    assert dub.probe(str(wide))["has_audio"]
    silent = test_video(tmp_path / "im.mp4", 1, "640x360", audio=False)
    joined = edit.concat([silent, src], tmp_path / "noi.mp4", "9:16")
    j = probe_mod.probe(joined)
    assert (j.width, j.height) == (1080, 1920) and 2.8 <= j.duration <= 3.3 and dub.probe(str(joined))["has_audio"]
    with pytest.raises(ValueError):
        edit.reframe(src, tmp_path / "x.mp4", "4:3")


# ── Làm video trọn vẹn ──
@needs_ffmpeg
def test_make_video_builtin_end_to_end(client, brand, tmp_path):
    bid = brand["id"]
    assets.save(brand, "bgm", "nhac.mp3", sine_mp3(tmp_path / "n.mp3"))
    assets.save(brand, "logo", "logo.png", png())
    assets.save(brand, "outro", "outro.mp4", test_video(tmp_path / "o.mp4", 1, "720x1280").read_bytes())
    brands.update_brand(bid, {"profile": {**brand["profile"], "voice": "Giọng mẫu",
                                         "video": {**brand["profile"]["video"], "landscape": True}}})
    r = client.post("/api/videos", json={"brand_id": bid, "topic": "Cá kho tộ"})
    assert r.status_code == 200, r.text
    job = client.get(f"/api/jobs/{r.json()['job']['id']}").json()
    assert job["status"] == "done", job
    c = store.get(job["result"]["content_id"])
    assert c["status"] == "ready" and c["kind"] == "video" and c["engine"] == "builtin" and c["aspect"] == "9:16"
    assert c["title"] == "Cá kho tộ (video mẫu)" and "Bếp nhà Mai" in c["body"]
    main = config.OUTPUT_DIR / c["media_path"].split(":", 1)[1]
    info = probe_mod.probe(main)
    assert (info.width, info.height) == (1080, 1920)          # có outro → nối về 1080×1920
    assert 15.5 <= c["duration_s"] <= 17.5 and dub.probe(str(main))["has_audio"]
    assert (config.OUTPUT_DIR / c["thumb_path"].split(":", 1)[1]).is_file()
    wide = config.OUTPUT_DIR / c["meta"]["renditions"]["16:9"].split(":", 1)[1]
    assert probe_mod.probe(wide).width == 1920 and wide.with_name(wide.stem + ".thumb.jpg").is_file()
    assert c["meta"]["bgm"] == "nhac.mp3" and c["meta"]["voice"] == "Giọng mẫu" and c["meta"]["script"]
    assert set(c["meta"]["variants"]) == {"facebook", "youtube", "tiktok"}
    proj = video_plan.project_dir(c["project_dir"])
    assert (proj / "cues.json").is_file() and (proj / "voice.wav").is_file()
    # Studio mở được dự án; thư viện thấy video đang dùng
    p = client.get(f"/api/studio/project/{c['project_dir']}").json()
    assert len(p["cues"]) == 4 and p["video_url"].startswith("/work/projects/")
    lib = client.get("/api/videos/library").json()["items"]
    assert any(x["ref"] == c["media_path"] and x["contents"] == [c["id"]] and x["thumb"] for x in lib)
    assert client.get("/out/" + main.name).status_code == 200
    # Đăng: kênh dọc dùng bản 9:16, kênh YouTube "landscape" dùng bản 16:9
    ch = channels.upsert_channel(base.ChannelInfo("mock", "m1", "Page A"), brand_id=bid)
    post = publishing.create_from_content(c["id"], [ch["id"]])[0]
    assert post["kind"] == "video" and post["media_path"] == c["media_path"]
    yt = {"platform": "youtube_channel", "settings": {"video_format": "landscape"}}
    assert publishing.media_for(c, yt) == c["meta"]["renditions"]["16:9"]
    assert publishing.build_request(post).media_path == str(main)


@needs_ffmpeg
def test_slideshow_needs_images_then_uses_them(client, brand):
    bid = brand["id"]
    r = client.post("/api/videos", json={"brand_id": bid, "topic": "Bánh flan", "engine": "slideshow", "duration": 15})
    job = client.get(f"/api/jobs/{r.json()['job']['id']}").json()
    assert job["status"] == "failed" and "Slideshow cần ảnh" in job["error"]
    assert store.get(r.json()["content"]["id"])["status"] == "failed"
    for color in ((200, 30, 30), (30, 200, 30)):
        assets.save(brand, "image", "anh.png", png(color, (600, 900)))
    r = client.post("/api/videos", json={"brand_id": bid, "topic": "Bánh flan", "engine": "slideshow", "duration": 15,
                                         "bgm": False, "landscape": False})
    job = client.get(f"/api/jobs/{r.json()['job']['id']}").json()
    assert job["status"] == "done", job
    c = store.get(job["result"]["content_id"])
    scenes = json.loads((video_plan.project_dir(c["project_dir"]) / "scene_plan.json").read_text())
    assert c["engine"] == "slideshow" and c["meta"]["bgm"] == "" and list(c["meta"]["renditions"]) == ["9:16"]
    assert scenes and "image" not in scenes[0]          # ảnh gán lúc dựng, không ghi đè kế hoạch


def test_video_validation_and_idea(client, brand):
    assert client.post("/api/videos", json={"brand_id": brand["id"], "topic": " "}).status_code == 400
    assert client.post("/api/videos", json={"brand_id": brand["id"], "topic": "x", "engine": "3d"}).status_code == 400
    assert client.post("/api/videos", json={"brand_id": brand["id"], "topic": "x", "engine": "skill"}).status_code == 400
    with pytest.raises(ValueError, match="phụ đề số 2"):
        video_plan.validate_cues([{"start": 0, "end": 2, "text": "a"}, {"start": 1, "end": 3, "text": "b"}])


def test_failed_render_marks_content_failed(client, brand, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("FFmpeg hỏng")
    monkeypatch.setattr(produce, "render_project", boom)
    idea_id = client.post(f"/api/brands/{brand['id']}/ideas", json={"lines": "Canh chua cá lóc"}).json()["items"][0]["id"]
    r = client.post("/api/videos", json={"brand_id": brand["id"], "idea_id": idea_id}).json()
    assert client.get(f"/api/jobs/{r['job']['id']}").json()["error"] == "FFmpeg hỏng"
    c = store.get(r["content"]["id"])
    assert c["status"] == "failed" and c["error"] == "FFmpeg hỏng" and c["title"].startswith("Canh chua cá lóc")
    assert client.get(f"/api/brands/{brand['id']}/ideas?status=used").json()["items"][0]["used_content_id"] == c["id"]


@needs_ffmpeg
def test_import_rendition_rerender_and_cues(client, brand, tmp_path):
    src = test_video(config.OUTPUT_DIR / "studio_xuat.mp4", 2, "720x1280")
    r = client.post("/api/videos/import", json={"brand_id": brand["id"], "ref": "output:studio_xuat.mp4", "title": "Video Studio"})
    assert r.status_code == 200, r.text
    c = r.json()
    assert c["status"] == "ready" and c["aspect"] == "9:16" and c["meta"]["variants"]["tiktok"]["text"]
    assert src.with_name("studio_xuat.thumb.jpg").is_file()
    c2 = client.post(f"/api/contents/{c['id']}/renditions", json={"aspect": "16:9", "mode": "crop"}).json()
    assert c2["meta"]["renditions"]["16:9"] == "output:studio_xuat_169.mp4"
    assert client.post("/api/videos/import", json={"brand_id": brand["id"], "ref": "output:../omnicast.db"}).status_code == 400
    assert client.post(f"/api/contents/{c['id']}/rerender").status_code == 400      # video nhập không dựng lại được
    # Dự án AI: sửa phụ đề rồi dựng lại
    job = client.post("/api/videos", json={"brand_id": brand["id"], "topic": "Gỏi cuốn", "bgm": False}).json()["job"]
    cid = client.get(f"/api/jobs/{job['id']}").json()["result"]["content_id"]
    cues = client.get(f"/api/contents/{cid}/cues").json()["cues"]
    cues[0]["text"] = "Câu mở đã sửa tay"
    assert client.put(f"/api/contents/{cid}/cues", json={"cues": cues}).json()["cues"][0]["text"] == "Câu mở đã sửa tay"
    bad = client.put(f"/api/contents/{cid}/cues", json={"cues": [{"start": 2, "end": 1, "text": "x"}]})
    assert bad.status_code == 400
    old = store.get(cid)["media_path"]
    j = client.post(f"/api/contents/{cid}/rerender").json()["job"]
    assert client.get(f"/api/jobs/{j['id']}").json()["status"] == "done"
    assert store.get(cid)["media_path"] != old and store.get(cid)["status"] == "ready"
    assert "Câu mở đã sửa tay" in (video_plan.project_dir(store.get(cid)["project_dir"]) / "subtitles.srt").read_text()


# ── Studio ──
@needs_ffmpeg
def test_studio_upload_preview_export_tts(client, tmp_path):
    assert client.get("/api/studio/voices").json()["voices"][0]["id"] == "Giọng mẫu"
    vid = test_video(tmp_path / "clip.mp4", 3, "720x1280")
    up = client.post("/api/studio/upload", files={"file": ("clip gốc.mp4", vid.read_bytes(), "video/mp4")}).json()
    assert up["has_audio"] and 2.9 <= up["duration"] <= 3.1 and up["url"].startswith("/work/uploads/")
    srt = client.post("/api/studio/parse_subs", json={"text": "1\n00:00:00,000 --> 00:00:01,500\nXin chào\n"}).json()
    body = {"cues": srt["cues"] + [{"start": 1.6, "end": 2.8, "text": "Câu thứ hai"}], "video": up["id"]}
    pv = client.post("/api/studio/preview", json=body).json()
    assert pv["audio"].startswith("/work/preview/") and len(pv["report"]) == 2
    ex = client.post("/api/studio/export", json={**body, "burn_subs": True, "original_volume": 0.2}).json()
    assert ex["video_ref"].startswith("output:") and client.get(ex["video"]).status_code == 200
    assert client.post("/api/studio/tts", json={"text": "Một.\n\nHai."}).json()["audio"].startswith("/out/tts_")
    assert client.post("/api/studio/parse_subs", json={"text": "rác"}).status_code == 400
    assert client.get("/api/studio/project/..%2F..").status_code in (400, 404)
    assert client.get("/studio.html").status_code == 200


# ── Engine skill ──
def test_skill_ctx_and_discover(brand, tmp_path):
    assert skill_ctx.avoid_block() == "" and skill_ctx.load()["video"]["cover_intro"] is True
    store.create(brand["id"], "video", "Phở bò Nam Định")
    with skill_ctx.use(brand):
        assert "Phở bò Nam Định" in skill_ctx.avoid_block()
    from omnicast.content import skills
    folder = Path.home() / ".claude" / "skills" / "mon-ngon"
    (folder / "scripts").mkdir(parents=True)
    (folder / "SKILL.md").write_text("---\nname: mon-ngon\ndescription: Video món ăn\n---\nHướng dẫn", encoding="utf-8")
    (folder / "scripts" / "render.py").write_text("def edge_tts_all(*a):\n    pass\n", encoding="utf-8")
    found = {s.id: s for s in skills.discover()}
    sk = found["claude:mon-ngon"]
    assert sk.renderable and sk.engine == "render" and skills.get("mon-ngon").id == sk.id


def test_make_video_with_skill_engine(client, brand, monkeypatch, tmp_path):
    """Engine skill: dùng kết quả của skill_video (giả lập) → thêm ảnh bìa, lưu nội dung, giữ thương hiệu trong ngữ cảnh."""
    from omnicast.media import skill_video
    seen = {}

    def fake_generate(skill_id, topic, extra, provider, model, voice, step, log_, agent=None):
        seen.update(skill=skill_id, avoid=skill_ctx.avoid_block(), brand=skill_ctx.current()["name"], agent=agent)
        step("render", 1.0); log_("dựng xong")
        proj = config.projects() / "skill_abc"
        proj.mkdir(parents=True)
        (proj / "cues.json").write_text(json.dumps([{"start": 0, "end": 1, "text": "Lời skill"}]), encoding="utf-8")
        out = config.OUTPUT_DIR / "skill_abc_video.mp4"
        out.parent.mkdir(parents=True, exist_ok=True)
        if shutil.which("ffmpeg"):
            test_video(out, 1, "720x1280")
        else:
            out.write_bytes(b"x")
        return {"project_id": "skill_abc", "path": out, "video_ref": "output:" + out.name, "caption": "Caption skill #mon",
                "title": "Video từ skill", "duration": 1.0}
    monkeypatch.setattr(skill_video, "generate", fake_generate)
    monkeypatch.setattr(produce, "theme_for", lambda b: render.Theme())
    store.create(brand["id"], "article", "Bún chả Hà Nội")
    r = client.post("/api/videos", json={"brand_id": brand["id"], "topic": "Bún bò", "engine": "skill",
                                         "skill": "mon-ngon", "bgm": False, "agent": False}).json()
    job = client.get(f"/api/jobs/{r['job']['id']}").json()
    assert job["status"] == "done", job
    c = store.get(r["content"]["id"])
    assert seen["skill"] == "mon-ngon" and seen["brand"] == "Bếp nhà Mai" and "Bún chả Hà Nội" in seen["avoid"]
    assert seen["agent"] is False
    assert c["title"] == "Video từ skill" and c["body"] == "Caption skill #mon" and c["meta"]["script"] == "Lời skill"
    assert c["media_path"] == "output:skill_abc_video.mp4" and c["thumb_path"] == "output:skill_abc_video.thumb.jpg"
