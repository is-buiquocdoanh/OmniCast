"""Dựng một dự án (scene_plan + cues) thành MP4 hoàn chỉnh theo thương hiệu.

Gốc: ClipForge ``studio/media/produce.py`` (545be41). Thêm theo hồ sơ thương hiệu: giọng đọc, tốc độ tối đa, màu/logo/font,
ảnh slideshow, intro/outro, nhạc nền, ảnh bìa (``<video>.thumb.jpg`` — adapter YouTube tự gắn) và bản ngang 16:9.

Trình tự: giọng (VieNeu, giữ ``gpu_lock``) → hình (Pillow + FFmpeg) → ghép giọng + phụ đề in cứng → intro/outro
→ nhạc nền → ảnh bìa → bản 16:9 (nếu bật).
"""
from __future__ import annotations

import json
import logging
import shutil
import uuid
from collections.abc import Callable
from pathlib import Path

import soundfile as sf

from omnicast import config
from omnicast.jobs import gpu_lock
from omnicast.media import assets, bgm, dub, edit, render

log = logging.getLogger("omnicast.produce")


def video_settings(brand: dict) -> dict:
    return dict(brand.get("profile", {}).get("video") or {})


def theme_for(brand: dict) -> render.Theme:
    v = video_settings(brand)
    return render.Theme.from_brand(brand, logo=assets.first(brand, "logo", str(v.get("logo") or "")),
                                   font=assets.first(brand, "font", str(v.get("font") or "")))


def voice_for(brand: dict, voice: str | None = None) -> str | None:
    """Giọng: yêu cầu > hồ sơ thương hiệu (``profile.voice``) > mặc định của VieNeu."""
    return (voice or str(brand.get("profile", {}).get("voice") or "")).strip() or None


def assign_images(scenes: list[dict], images: list[Path]) -> list[dict]:
    """Slideshow: gán lần lượt ảnh cho từng cảnh (ít ảnh hơn cảnh thì quay vòng)."""
    if not images:
        return scenes
    return [{**s, "image": str(images[i % len(images)])} for i, s in enumerate(scenes)]


def _ref(path: Path) -> str:
    return "output:" + path.name


def render_project(project: Path, brand: dict, voice: str | None = None, engine: str = "builtin",
                   images: list[Path] | None = None, bgm_on: bool | None = None, landscape: bool | None = None,
                   step: Callable[[float, str], None] = lambda p, m: None) -> dict:
    """Dựng dự án thành ``output/<tên>.mp4``. Trả về đường dẫn + thông tin để lưu vào ``contents``."""
    v = video_settings(brand)
    scenes = json.loads((project / "scene_plan.json").read_text(encoding="utf-8"))
    raw_cues = json.loads((project / "cues.json").read_text(encoding="utf-8"))
    meta = json.loads((project / "metadata.json").read_text(encoding="utf-8"))
    if not isinstance(scenes, list) or not scenes or not isinstance(raw_cues, list) or not raw_cues:
        raise ValueError("Dự án thiếu phân cảnh hoặc lời thoại.")
    cues = [dub.Cue(i + 1, float(c["start"]), float(c["end"]), str(c["text"]).strip())
            for i, c in enumerate(raw_cues) if str(c.get("text", "")).strip()]
    if not cues:
        raise ValueError("Dự án không có lời thoại để lồng tiếng.")
    if engine == "slideshow":
        images = images if images is not None else assets.images(brand)
        if not images:
            raise ValueError("Slideshow cần ảnh: thêm ảnh vào Tài sản của thương hiệu (Thương hiệu → Video) "
                             "hoặc chọn engine Motion graphics.")
        scenes = assign_images(scenes, images)
    duration = max(float(meta.get("duration_seconds", 45)), cues[-1].end + 0.5)   # không cắt mất câu cuối
    stem = f"{brand['slug'][:24]}_{project.name}_{uuid.uuid4().hex[:6]}"
    out = config.OUTPUT_DIR / f"{stem}.mp4"
    voice_wav = project / "voice.wav"
    voice = voice_for(brand, voice)
    try:
        max_speed = max(1.0, min(2.0, float(v.get("max_speed", 1.4))))
    except (TypeError, ValueError):
        max_speed = 1.4

    step(0.05, "🔊 Đang đọc lời thoại (VieNeu)…")
    with gpu_lock:
        track, sr, report = dub.build_dub_track(cues, voice=voice, max_speed=max_speed, total_duration=duration,
                                                log=lambda m: step(0.1, m))
    duration = max(duration, len(track) / sr)
    sf.write(str(voice_wav), track, sr)

    step(0.35, "🎬 Đang dựng hình…")
    theme = theme_for(brand)
    silent = project / "video.mp4"
    render.render(scenes, duration, silent, theme)

    step(0.65, "🔤 Ghép giọng + phụ đề…")
    config.OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    main = project / "main.mp4"
    burn = v.get("burn_subs", True)
    dub.mux_video(str(silent), str(voice_wav), str(main), original_volume=0,
                  burn_subs=str(project / "subtitles.srt") if burn else None, has_audio=False, duration=duration)

    clips = [p for p in (assets.first(brand, "intro", str(v.get("intro") or "")), main,
                         assets.first(brand, "outro", str(v.get("outro") or ""))) if p]
    if len(clips) > 1:
        step(0.75, "🎞️ Nối intro/outro…")
        edit.concat(clips, out, "9:16")
    else:
        shutil.copyfile(main, out)

    step(0.82, "🎵 Nhạc nền…")
    music = bgm.apply(out, brand, bgm_on, log_=lambda m: step(0.84, m))

    step(0.88, "🖼️ Ảnh bìa…")
    first_image = Path(scenes[0]["image"]) if scenes[0].get("image") else None
    title = meta.get("title") or meta.get("topic") or ""
    thumb = render.thumbnail(title, out.with_name(out.stem + ".thumb.jpg"), theme, (720, 1280), first_image)

    renditions = {"9:16": _ref(out)}
    if landscape if landscape is not None else bool(v.get("landscape", False)):
        step(0.92, "↔️ Bản ngang 16:9 cho YouTube…")
        wide = edit.reframe(out, out.with_name(out.stem + "_169.mp4"), "16:9", str(v.get("reframe_mode") or "blur"))
        render.thumbnail(title, wide.with_name(wide.stem + ".thumb.jpg"), theme, (1280, 720), first_image)
        renditions["16:9"] = _ref(wide)
    info = dub.probe(str(out))
    step(1.0, "✅ Xong")
    return {"path": out, "media_path": _ref(out), "thumb_path": _ref(thumb), "duration": round(info["duration"], 2),
            "renditions": renditions, "voice": voice or "", "bgm": music, "report": report,
            "intro": bool(len(clips) > 1)}
