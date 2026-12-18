# Chép từ ClipForge `studio/media/skill_video.py` commit 545be41: chỉ đổi import; lịch sử chủ đề + cài đặt chung → `content/skill_ctx.py`.
"""Tạo video bằng Claude skill: AI viết video.json theo SKILL.md → VieNeu đọc từng cảnh → render.py của skill dựng MP4.

Kết quả có giọng tiếng Việt (VieNeu, offline), vietsub karaoke khớp tuyệt đối vì render.py canh hình theo thời
lượng từng file giọng.
"""
from __future__ import annotations

import importlib.util
import json
import logging
import os
import shutil
import subprocess
import sys
import uuid
from collections.abc import Callable
from pathlib import Path

import numpy as np
import soundfile as sf

from omnicast import config
from omnicast.ai import providers
from omnicast.content import skill_ctx as topics
from omnicast.content import skills
from omnicast.jobs import gpu_lock
from omnicast.media import dub, skill_style
from omnicast.media import tts as core

log = logging.getLogger("omnicast.skill_video")
RUNNER = Path(__file__).with_name("skill_runner.py")

TASK = """Bạn đang chạy trong một hệ thống TỰ ĐỘNG tạo video. Hệ thống tự lo phần đọc giọng và render.
Nhiệm vụ của bạn: làm Bước 1 (khoá chủ đề vào đúng 1 ý) và Bước 3 (viết video.json) của skill phía trên.
{web}
KHÔNG chạy render, KHÔNG hỏi lại. Trả về DUY NHẤT nội dung file video.json (một JSON object hợp lệ, đúng schema của
skill: title, slug, accent, meta, caption, hashtags, scenes[...], sources), không markdown, không giải thích."""

SYSTEM = "Bạn là bộ phận viết kịch bản trong một hệ thống TỰ ĐỘNG tạo video. Làm đúng yêu cầu, không hỏi lại, không giải thích."

MODELS_NOTE = """
MÔ HÌNH 3D: hệ thống KHÔNG cho viết code mô hình mới — bỏ qua mọi bước sửa engine3d.py, preview, soát ảnh trong skill.
Chỉ được dùng đúng các tên có sẵn sau cho `mode3d` (hook/gotcha) và `mode` (scene "type": "3d"): {names}.
Chủ đề có mô hình hợp → dùng theo quy tắc chất lượng của skill. Chủ đề KHÔNG có mô hình hợp → KHÔNG dùng mode3d và
không dùng scene 3d (không mượn mô hình của chủ đề khác); làm bằng các loại scene 2D."""


def _render_module(sk: skills.Skill):
    path = Path(sk.path) / "scripts" / "render.py"
    spec = importlib.util.spec_from_file_location(f"skill_{abs(hash(sk.path))}", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod, path


def plan(sk: skills.Skill, topic: str, extra: str = "", provider: str | None = None, model: str | None = None) -> dict:
    """AI viết video.json theo hướng dẫn của skill."""
    if not topic.strip():
        raise ValueError("Hãy nhập chủ đề video.")
    choice = providers.resolve(provider, model)
    web = providers.has_web(choice.provider)
    # Tài liệu skill đi theo prompt (stdin): dòng lệnh Windows giới hạn ~32 nghìn ký tự, không nhét vào --system-prompt
    prompt = skills.instructions(sk) + "\n\n" + TASK.format(
        web="Bạn có công cụ tra web: dùng để kiểm chứng số liệu (Bước 2) rồi ghi vào `sources`." if web
        else "Không có công cụ tra cứu: chỉ dùng số liệu bạn chắc chắn tuyệt đối, không chắc thì bỏ.")
    if sk.models3d:
        prompt += MODELS_NOTE.format(names=", ".join(sk.models3d))
    prompt += f"\n\nChủ đề video: {topic.strip()}"
    if extra.strip():
        prompt += f"\n\nYêu cầu bổ sung của người dùng (bắt buộc tuân thủ):\n{extra.strip()}"
    prompt += skill_style.brief(config.projects())
    prompt += topics.avoid_block()

    def ask(p: str) -> dict:
        video = providers.complete_json(p, SYSTEM, provider=choice.provider, model=choice.model, max_tokens=16000, web=web)
        scenes = video.get("scenes")
        if not isinstance(scenes, list) or len(scenes) < 2 or not all(isinstance(s, dict) and s.get("narration") for s in scenes):
            raise ValueError("AI trả về video.json thiếu cảnh hoặc lời đọc.")
        return video

    video = ask(prompt)
    bad = bad_models(video, sk.models3d)
    if bad:                                     # tên mô hình không có trong engine3d.py → render.py chết (MODELS[mode])
        log.info("AI dùng mô hình 3D không có (%s), nhờ viết lại", ", ".join(bad))
        video = ask(prompt + f"\n\nLần trước bạn dùng mô hình 3D KHÔNG tồn tại: {', '.join(bad)}. Viết lại toàn bộ "
                    f"video.json, chỉ dùng: {', '.join(sk.models3d)} — hoặc bỏ 3D ở cảnh không có mô hình hợp.")
        strip_models(video, sk.models3d)
    return video


def bad_models(video: dict, allowed: list[str]) -> list[str]:
    """Tên mô hình 3D trong video.json không có trong skill (chỉ kiểm khi skill có engine3d)."""
    if not allowed:
        return []
    used = [sc.get("mode") if sc.get("type") == "3d" else sc.get("mode3d") for sc in video.get("scenes", [])]
    return sorted({m for m in used if m and m not in allowed})


def strip_models(video: dict, allowed: list[str]) -> None:
    """Chốt chặn cuối: gỡ mô hình không tồn tại. Cảnh 3d mất mô hình → cảnh `image` (giữ tiêu đề, chú thích)."""
    for i, sc in enumerate(video.get("scenes", [])):
        if sc.get("type") == "3d" and sc.get("mode") not in allowed:
            video["scenes"][i] = {k: v for k, v in sc.items() if k not in ("mode", "tag", "view_h")} | {"type": "image"}
        elif sc.get("mode3d") and sc["mode3d"] not in allowed:
            for k in ("mode3d", "view_h"):
                sc.pop(k, None)


def produce(sk: skills.Skill, video: dict, voice: str | None = None,
            step: Callable[[str, float], None] = lambda k, p: None, log_: Callable[[str], None] = log.info,
            project: Path | None = None) -> dict:
    """VieNeu đọc từng cảnh → render.py của skill dựng MP4. Trả về đường dẫn video + caption."""
    if not sk.renderable:
        raise ValueError(f"Skill '{sk.name}' không có scripts/render.py nên không dựng video được.")
    mod, render_py = _render_module(sk)
    project = project or config.projects() / f"skill_{uuid.uuid4().hex[:10]}"
    work = project / "voices"
    work.mkdir(parents=True, exist_ok=True)
    (project / "video.json").write_text(json.dumps(video, ensure_ascii=False, indent=2), encoding="utf-8")
    try:
        voices_json = _synthesize(mod, video, work, voice, step, log_)
        return render_existing(sk, project, video, voices_json, step, log_)
    except Exception as exc:                    # dự án hỏng vẫn hiện trong "Dự án gần đây" kèm lý do
        _write_metadata(project, sk, video, error=str(exc)[-400:])
        raise


def _synthesize(mod, video: dict, work: Path, voice: str | None, step, log_) -> Path:
    """VieNeu đọc từng cảnh; trả về voices.json (danh sách file giọng cho skill_runner)."""
    pron = mod.load_pron()
    texts = [mod.tts_text(sc, pron) for sc in video["scenes"]]
    tts = core.get_tts()
    paths = []
    log_(f"🔊 VieNeu đọc {len(texts)} cảnh…")
    with gpu_lock:
        wavs = tts.infer_batch(texts, voice=voice or None, temperature=0.8, apply_watermark=True)
    for i, w in enumerate(wavs):
        p = work / f"scene_{i:02d}.wav"
        sf.write(str(p), dub.trim_silence(np.asarray(w, dtype=np.float32), tts.sample_rate), tts.sample_rate)
        paths.append(str(p))
        step("render", 0.3 * (i + 1) / len(wavs))
    voices_json = work / "voices.json"
    voices_json.write_text(json.dumps(paths), encoding="utf-8")
    return voices_json


def _write_metadata(project: Path, sk: skills.Skill, video: dict, **extra) -> dict:
    metadata = {"title": video.get("title", ""), "description": video.get("caption", ""),
                "hashtags": video.get("hashtags", []), "source": "skill", "skill": sk.name,
                "sources": video.get("sources", []), **extra}
    (project / "metadata.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
    return metadata


def render_existing(sk: skills.Skill, project: Path, video: dict, voices_json: Path,
                    step: Callable[[str, float], None] = lambda k, p: None,
                    log_: Callable[[str], None] = log.info) -> dict:
    """Dựng MP4 từ video.json + file giọng đã có. Xong: chép vào output/ (Thư viện) và ghi metadata."""
    _, render_py = _render_module(sk)
    if skill_style.keep_original_look(video):          # giao diện Neon gốc: màu nhấn cyan, không theme
        (project / "video.json").write_text(json.dumps(video, ensure_ascii=False, indent=2), encoding="utf-8")
    log_("🎬 Skill đang dựng video (≈ 2 giây xử lý cho mỗi giây video)…")
    out = project / "out"
    # Không ép UTF-8 thì Windows dùng cp1252 cho stdout của tiến trình con → print("▶ …") của render.py làm nó chết
    env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}
    r = subprocess.run([sys.executable, str(RUNNER), str(render_py), str(project / "video.json"), str(out), str(voices_json)],
                       cwd=project, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=3600,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if r.returncode != 0:
        raise RuntimeError("render.py của skill lỗi: " + (r.stderr or r.stdout).strip()[-600:])
    mp4s = sorted(out.glob("*.mp4"), key=lambda p: p.stat().st_mtime, reverse=True)
    if not mp4s:
        raise RuntimeError("render.py chạy xong nhưng không thấy file MP4.")
    step("render", 1.0)
    final = config.OUTPUT_DIR / f"{project.name}_{mp4s[0].name}"
    shutil.copy2(mp4s[0], final)
    offset = add_cover(sk, project, video, final, out, log_)

    caption = (out / "caption.txt").read_text(encoding="utf-8").strip() if (out / "caption.txt").exists() else ""
    if not caption:
        tags = " ".join(video.get("hashtags") or [])
        caption = "\n\n".join(x for x in (video.get("caption"), tags) if x)
    srt = next((f for f in sorted(out.glob("*.srt")) if not f.name.endswith((".en.srt", "_tts.srt"))), None)
    if srt:                                     # để Studio mở được dự án (?project=)
        cues = [{"start": c.start + offset, "end": c.end + offset, "text": c.text}
                for c in dub.parse_subtitles(srt.read_text(encoding="utf-8"))]
        (project / "cues.json").write_text(json.dumps(cues, ensure_ascii=False, indent=2), encoding="utf-8")
    metadata = _write_metadata(project, sk, video, duration_seconds=round(float(dub.probe(str(final))["duration"]), 1))
    shutil.rmtree(out / "_work", ignore_errors=True)
    return {"project_id": project.name, "path": final, "video_ref": "output:" + final.name, "caption": caption,
            "title": metadata["title"], "duration": metadata["duration_seconds"]}


def is_landscape(video: Path) -> bool:
    try:
        r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                            "-of", "json", str(video)], capture_output=True, text=True, check=True,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        st = json.loads(r.stdout)["streams"][0]
        return int(st["width"]) > int(st["height"])
    except (OSError, subprocess.CalledProcessError, ValueError, KeyError, IndexError):
        return False


def thumb_path(video: Path) -> Path:
    """Thumbnail đi kèm video ngang trong output/: ``<tên>.thumb.jpg`` (đăng YouTube tự gắn làm ảnh bìa)."""
    return video.with_name(video.stem + ".thumb.jpg")


def add_cover(sk: skills.Skill, project: Path, video: dict, final: Path, out: Path,
              log_: Callable[[str], None] = log.info) -> float:
    """Ảnh bìa 1 giây đầu video (bật/tắt trong cài đặt). Trả về số giây đã chèn (để lùi phụ đề cho Studio)."""
    from omnicast.content import skill_ctx as settings  # nạp muộn: tránh vòng import
    from omnicast.media import cover_art
    fonts = Path(sk.path) / "assets" / "fonts"
    render_py = Path(sk.path) / "scripts" / "render.py"
    times = skill_style.scene_times(out / "script.md")
    if is_landscape(final):
        # Video ngang (bài học YouTube): không chèn vào video, làm thumbnail 1280×720 để đăng YouTube kèm theo
        try:
            log_("🖼️ Dựng thumbnail nhiều mô hình cho YouTube…")
            th = cover_art.build(render_py, project, video, times, fonts, project / "thumbnail.jpg", landscape=True)
            if th:
                shutil.copy2(th, thumb_path(final))
        except Exception as exc:   # noqa: BLE001 — không có thumbnail vẫn giữ video
            log_(f"⚠️ Không dựng được thumbnail ({exc}).")
        return 0.0
    if not settings.load()["video"].get("cover_intro", True):
        return 0.0
    try:
        log_("🖼️ Dựng ảnh cover 1 giây đầu (nhiều mô hình)…")
        cover = None
        try:
            cover = cover_art.build(render_py, project, video, times, fonts, project / "cover.png")
        except Exception as exc:   # noqa: BLE001 — vẽ mô hình lỗi → ảnh bìa chữ
            log_(f"⚠️ Không vẽ được mô hình cho cover ({exc}) — dùng cover chữ.")
        if cover is None:                       # video không có mô hình 3D: ảnh bìa chữ trên nền khung hình
            t = skill_style.backdrop_time(times)
            bg = skill_style.grab_frame(final, t, project / "cover_bg.png") if t is not None else None
            cover = skill_style.make_cover(video, bg, fonts, project / "cover.png")
        skill_style.prepend_cover(final, cover)
        return skill_style.COVER_SECONDS
    except Exception as exc:   # noqa: BLE001 — không có cover vẫn giữ video
        log_(f"⚠️ Không dựng được cover ({exc}) — video giữ nguyên.")
        return 0.0


def generate(skill_id: str, topic: str, extra: str = "", provider: str | None = None, model: str | None = None,
             voice: str | None = None, step: Callable[[str, float], None] = lambda k, p: None,
             log_: Callable[[str], None] = log.info, agent: bool | None = None) -> dict:
    """``agent``: None = tự bật khi được (skill có engine3d + Claude Code), False = chỉ viết kịch bản như cũ."""
    sk = skills.get(skill_id)
    from omnicast.media import skill_agent  # nạp muộn: skill_agent dùng produce/strip_models của file này
    if agent is not False and skill_agent.supported(sk, provider, model):
        out = skill_agent.generate(sk, topic, extra, providers.resolve(provider, model).model, voice, step, log_)
        topics.record(out["title"], out["project_id"])
        return out
    if sk.engine == "build3d":
        # Nạp muộn: skill_3d dùng _write_metadata của file này
        from omnicast.media import skill_3d
        out = skill_3d.generate(sk, topic, extra, provider, model, voice, step, log_)
        topics.record(out["title"], out["project_id"])
        return out
    log_(f"✍️ AI viết kịch bản theo skill {sk.name}…")
    step("plan", 0.1)
    video = plan(sk, topic, extra, provider, model)
    step("plan", 1.0)
    log_(f"📝 {video.get('title', '')} · {len(video['scenes'])} cảnh")
    out = produce(sk, video, voice, step, log_)
    topics.record(out["title"], out["project_id"])
    return out
