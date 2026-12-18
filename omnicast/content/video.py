"""Làm video cho một thương hiệu: chủ đề/ý tưởng → kịch bản → dựng MP4 → lưu ``contents`` (kind=video) → biến thể đăng.

Engine (chọn theo yêu cầu, không thì ``profile.video.engine`` của thương hiệu):
- ``builtin``   motion graphics: thẻ chữ + biểu tượng vector theo màu/logo thương hiệu (không cần gì thêm ngoài FFmpeg).
- ``slideshow`` ảnh của thương hiệu (Tài sản → Ảnh) + chữ + giọng đọc + phụ đề — cho thương hiệu có ảnh sản phẩm/món ăn…
- ``skill``     skill Claude dựng video (kiểu robotics-tiktok-video / 3D explainer) — chép nguyên engine từ ClipForge.

Cả ba đều dùng giọng VieNeu (giọng chọn trong hồ sơ), nhạc nền + ảnh bìa + bản 16:9 theo hồ sơ thương hiệu.
"""
from __future__ import annotations

import json
import logging
import shutil
from pathlib import Path

from omnicast import config, jobs
from omnicast.brands import service as brands
from omnicast.content import ideas, prompts, skill_ctx, store, variants, video_plan
from omnicast.media import bgm, edit, produce, render

log = logging.getLogger("omnicast.video")
ENGINES = {"builtin": "Motion graphics (chữ + biểu tượng)", "slideshow": "Slideshow ảnh của thương hiệu",
           "skill": "Skill Claude (video kỹ thuật / 3D)"}


def settings_for(brand: dict, body: dict) -> dict:
    """Gộp yêu cầu (từ giao diện) với hồ sơ thương hiệu."""
    v = produce.video_settings(brand)
    engine = str(body.get("engine") or v.get("engine") or "builtin")
    if engine not in ENGINES: raise ValueError(f"Engine video không hỗ trợ: {engine}")
    skill = str(body.get("skill") or v.get("skill") or "")
    if engine == "skill" and not skill: raise ValueError("Hãy chọn skill dựng video (Thương hiệu → Video, hoặc trong form)")
    try:
        duration = max(15, min(int(body.get("duration") or v.get("duration") or 45), 180))
    except (TypeError, ValueError):
        raise ValueError("Thời lượng không hợp lệ") from None
    return {"engine": engine, "skill": skill, "duration": duration, "voice": produce.voice_for(brand, body.get("voice")),
            "bgm": body.get("bgm") if isinstance(body.get("bgm"), bool) else None,
            "landscape": body.get("landscape") if isinstance(body.get("landscape"), bool) else None,
            "agent": body.get("agent") if isinstance(body.get("agent"), bool) else None}


def start(brand_id: int, topic: str = "", idea_id: int | None = None, extra: str = "", body: dict | None = None,
          provider: str | None = None, model: str | None = None, with_variants: bool = True) -> dict:
    """Tạo nội dung ở trạng thái ``generating`` + việc nền dựng video. Trả về ``{"content": …, "job": …}``."""
    body = body or {}
    brand = brands.get_brand(brand_id)
    opts = settings_for(brand, body)
    angle = ""
    if idea_id:
        idea = ideas.get(idea_id)
        if idea["brand_id"] != brand_id: raise ValueError("Ý tưởng không thuộc thương hiệu này")
        topic, angle = topic.strip() or idea["title"], idea["angle"]
    topic = topic.strip()
    if not topic: raise ValueError("Hãy nhập chủ đề hoặc chọn một ý tưởng")
    choice = prompts.ai_choice(brand, provider, model)
    content = store.create(brand_id, "video", topic, "", idea_id=idea_id, engine=opts["engine"], status="generating",
                           meta={"topic": topic, "angle": angle, "extra": extra.strip(), "options": opts,
                                 "ai": f"{choice.provider}/{choice.model}"})
    if idea_id:
        ideas.mark_used(idea_id, content["id"])

    def run(progress):
        with skill_ctx.use(brand):
            try:
                result = _make(brand, content["id"], topic, angle, extra, opts, choice, progress)
            except Exception as exc:
                store.update(content["id"], {"status": "failed", "error": str(exc)[-600:]})
                raise
        if with_variants:
            progress(0.97, "✍️ Viết caption cho từng nền tảng…")
            _variants(content["id"], choice)
        store.update(content["id"], {"status": "ready", "error": ""})
        return {"content_id": content["id"], "title": result["title"], "media_path": result["media_path"]}
    job = jobs.submit("content.video", run, brand_id=brand_id, ref_type="content", ref_id=content["id"],
                      message="Đang chờ dựng video…")
    return {"content": store.get(content["id"]), "job": job}


def _variants(content_id: int, choice) -> None:
    try:
        variants.generate(content_id, provider=choice.provider, model=choice.model)
    except Exception as exc:   # noqa: BLE001 — video đã có; caption AI lỗi thì cắt ghép và báo
        content = variants.generate(content_id, use_ai=False)
        warn = [*content["meta"].get("warnings", []), f"Caption AI lỗi, đã dùng bản cắt ghép: {exc}"]
        store.update(content_id, {"meta": {"warnings": warn}})


def _make(brand: dict, content_id: int, topic: str, angle: str, extra: str, opts: dict, choice, progress) -> dict:
    if opts["engine"] == "skill":
        return _make_skill(brand, content_id, topic, extra, opts, choice, progress)
    progress(0.05, "✍️ AI viết kịch bản + phân cảnh…")
    plan = video_plan.generate(brand, topic, opts["duration"], angle, extra, choice.provider, choice.model)
    meta = plan["metadata"]
    store.update(content_id, {"title": meta.get("title") or topic, "project_dir": plan["project"].name})
    out = produce.render_project(plan["project"], brand, opts["voice"], opts["engine"], bgm_on=opts["bgm"],
                                 landscape=opts["landscape"], step=lambda p, m: progress(0.15 + 0.8 * p, m))
    title = meta.get("title") or topic
    warnings = [f"Có từ cấm: {', '.join(found)}"] if (found := prompts.banned_found(brand, meta.get("script") or "")) else []
    late = [r for r in out["report"] if r["status"] != "ok"]
    if late:
        warnings.append(f"{len(late)} câu thoại dài hơn khung phụ đề (đã đọc nhanh/lấn sang câu sau) — xem trong Studio")
    store.update(content_id, {
        "title": title, "body": str(meta.get("description") or title).strip(),
        "media_path": out["media_path"], "thumb_path": out["thumb_path"], "duration_s": out["duration"], "aspect": "9:16",
        "meta": {"script": meta.get("script") or "", "hashtags": prompts.hashtags(meta.get("hashtags")),
                 "renditions": out["renditions"], "voice": out["voice"], "bgm": out["bgm"], "warnings": warnings,
                 "content_notes": meta.get("content_notes") or ""}})
    return {"title": title, "media_path": out["media_path"]}


def _make_skill(brand: dict, content_id: int, topic: str, extra: str, opts: dict, choice, progress) -> dict:
    from omnicast.media import skill_video  # nạp muộn: engine skill nặng, chỉ cần khi dùng
    steps = {"plan": (0.05, 0.25), "voice": (0.25, 0.5), "render": (0.5, 0.9)}
    last = {"msg": "Đang làm theo skill…", "value": 0.05}

    def step(key: str, p: float) -> None:
        a, b = steps.get(key, (0.1, 0.9))
        last["value"] = a + (b - a) * max(0.0, min(1.0, p))
        progress(last["value"], last["msg"])

    def log_(msg: str) -> None:
        last["msg"] = str(msg)[:200]
        progress(last["value"], last["msg"])

    out = skill_video.generate(opts["skill"], topic, extra, choice.provider, choice.model, opts["voice"], step, log_,
                               agent=opts["agent"])
    final = Path(out["path"])
    project = config.projects() / out["project_id"]
    music = bgm.apply(final, brand, opts["bgm"], log_=log_)
    theme = produce.theme_for(brand)
    thumb = final.with_name(final.stem + ".thumb.jpg")
    landscape = edit_is_landscape(final)
    if not thumb.is_file():
        render.thumbnail(out["title"], thumb, theme, (1280, 720) if landscape else (720, 1280))
    renditions = {("16:9" if landscape else "9:16"): "output:" + final.name}
    want_wide = opts["landscape"] if opts["landscape"] is not None else bool(produce.video_settings(brand).get("landscape"))
    if want_wide and not landscape:
        progress(0.93, "↔️ Bản ngang 16:9…")
        wide = edit.reframe(final, final.with_name(final.stem + "_169.mp4"), "16:9")
        render.thumbnail(out["title"], wide.with_name(wide.stem + ".thumb.jpg"), theme, (1280, 720))
        renditions["16:9"] = "output:" + wide.name
    caption = str(out.get("caption") or "")
    store.update(content_id, {
        "title": out["title"] or topic, "body": caption or out["title"] or topic, "media_path": "output:" + final.name,
        "thumb_path": "output:" + thumb.name, "duration_s": out.get("duration"), "aspect": "16:9" if landscape else "9:16",
        "project_dir": out["project_id"] if project.is_dir() else "",
        "meta": {"renditions": renditions, "bgm": music, "voice": opts["voice"] or "", "skill": opts["skill"],
                 "script": _skill_script(project)}})
    return {"title": out["title"] or topic, "media_path": "output:" + final.name}


def edit_is_landscape(path: Path) -> bool:
    from omnicast.media import probe
    try:
        info = probe.probe(path)
        return info.width > info.height
    except Exception:   # noqa: BLE001
        return False


def _skill_script(project: Path) -> str:
    cues = video_plan.load(project)["cues"] if project.is_dir() else []
    return " ".join(str(c.get("text", "")) for c in cues)[:6000]


def import_video(brand_id: int, ref: str, title: str, description: str = "", landscape: bool | None = None,
                 with_variants: bool = True) -> dict:
    """Video có sẵn (Studio xuất ra, hoặc tải lên) → nội dung của thương hiệu để đăng."""
    from omnicast.media import probe
    brand = brands.get_brand(brand_id)
    src = library_path(ref)
    title = (title or "").strip() or src.stem
    info = probe.probe(src)
    theme = produce.theme_for(brand)
    thumb = src.with_name(src.stem + ".thumb.jpg")
    tall = info.height >= info.width
    if not thumb.is_file():
        render.thumbnail(title, thumb, theme, (720, 1280) if tall else (1280, 720))
    aspect = "9:16" if tall else "16:9"
    renditions = {aspect: "output:" + src.name}
    want_wide = landscape if landscape is not None else bool(produce.video_settings(brand).get("landscape"))
    if want_wide and tall:
        wide = edit.reframe(src, src.with_name(src.stem + "_169.mp4"), "16:9")
        render.thumbnail(title, wide.with_name(wide.stem + ".thumb.jpg"), theme, (1280, 720))
        renditions["16:9"] = "output:" + wide.name
    content = store.create(brand_id, "video", title, (description or "").strip() or title, engine="import",
                           meta={"topic": title, "renditions": renditions,
                                 "hashtags": prompts.hashtags(brand["profile"].get("default_hashtags"))})
    content = store.update(content["id"], {"media_path": "output:" + src.name, "thumb_path": "output:" + thumb.name,
                                           "duration_s": round(info.duration, 2), "aspect": aspect})
    if with_variants:
        variants.generate(content["id"], use_ai=False)
    return store.get(content["id"])


def library_path(ref: str) -> Path:
    """``output:<tên>.mp4`` → đường dẫn trong thư mục output (chống path traversal)."""
    name = str(ref or "")
    if name.startswith("output:"):
        name = name[len("output:"):]
    if not name or Path(name).name != name or Path(name).suffix.lower() != ".mp4":
        raise ValueError("Mã video không hợp lệ")
    root = config.OUTPUT_DIR.resolve()
    path = (root / name).resolve()
    if path.parent != root or not path.is_file():
        raise LookupError("Không thấy video trong thư viện")
    return path


def library() -> list[dict]:
    """Video MP4 trong thư mục output (mới nhất trước) + nội dung nào đang dùng."""
    used: dict[str, list[int]] = {}
    for c in store.list_contents(kind="video", limit=1000):
        for ref in {c["media_path"], *(c["meta"].get("renditions") or {}).values()}:
            if ref:
                used.setdefault(ref, []).append(c["id"])
    out = []
    root = config.OUTPUT_DIR
    if root.is_dir():
        for f in sorted(root.glob("*.mp4"), key=lambda p: p.stat().st_mtime, reverse=True):
            if f.name.endswith(".bgm_tmp.mp4"):
                continue
            ref = "output:" + f.name
            thumb = f.with_name(f.stem + ".thumb.jpg")
            out.append({"ref": ref, "name": f.name, "size": f.stat().st_size, "url": "/out/" + f.name,
                        "thumb": "/out/" + thumb.name if thumb.is_file() else "", "contents": used.get(ref, [])})
    return out


def make_rendition(content_id: int, aspect: str = "16:9", mode: str = "blur") -> dict:
    """Thêm bản khung khác cho nội dung video (vd 16:9 cho YouTube)."""
    content = store.get(content_id)
    if content["kind"] != "video" or not content["media_path"]: raise ValueError("Nội dung này không có video")
    if aspect not in edit.SIZES: raise ValueError("Tỉ lệ khung không hỗ trợ")
    src = library_path(content["media_path"])
    tag = aspect.replace(":", "")
    out = edit.reframe(src, src.with_name(f"{src.stem}_{tag}.mp4"), aspect, mode)
    if aspect == "16:9":
        brand = brands.get_brand(content["brand_id"])
        render.thumbnail(content["title"], out.with_name(out.stem + ".thumb.jpg"), produce.theme_for(brand), (1280, 720))
    renditions = {**(content["meta"].get("renditions") or {}), aspect: "output:" + out.name}
    return store.update(content_id, {"meta": {"renditions": renditions}})


def rerender(content_id: int) -> dict:
    """Dựng lại video từ dự án (sau khi sửa phụ đề/giọng trong hồ sơ) — giữ nguyên kịch bản."""
    content = store.get(content_id)
    if content["engine"] not in ("builtin", "slideshow") or not content["project_dir"]:
        raise ValueError("Chỉ dựng lại được video làm bằng Motion graphics / Slideshow")
    brand = brands.get_brand(content["brand_id"])
    project = video_plan.project_dir(content["project_dir"])
    opts = content["meta"].get("options") or {}

    def run(progress):
        store.update(content_id, {"status": "generating"})
        try:
            out = produce.render_project(project, brand, opts.get("voice"), content["engine"], bgm_on=opts.get("bgm"),
                                         landscape=opts.get("landscape"), step=lambda p, m: progress(p, m))
        except Exception as exc:
            store.update(content_id, {"status": "failed", "error": str(exc)[-600:]})
            raise
        store.update(content_id, {"status": "ready", "error": "", "media_path": out["media_path"],
                                  "thumb_path": out["thumb_path"], "duration_s": out["duration"],
                                  "meta": {"renditions": out["renditions"]}})
        return {"content_id": content_id, "media_path": out["media_path"]}
    return jobs.submit("content.video", run, brand_id=brand["id"], ref_type="content", ref_id=content_id)


def save_cues(content_id: int, cues: list[dict]) -> dict:
    """Sửa lời thoại/phụ đề của dự án (rồi ``rerender``)."""
    content = store.get(content_id)
    project = video_plan.project_dir(content["project_dir"])
    clean = video_plan.validate_cues(cues)
    (project / "cues.json").write_text(json.dumps(clean, ensure_ascii=False, indent=2), encoding="utf-8")
    video_plan.write_srt(clean, project / "subtitles.srt")
    return video_plan.load(project)


def cleanup_project(project_id: str) -> None:
    try:
        shutil.rmtree(video_plan.project_dir(project_id))
    except (LookupError, ValueError, OSError):
        pass

