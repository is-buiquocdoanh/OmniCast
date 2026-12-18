# Chép từ ClipForge `studio/media/skill_3d.py` commit 545be41: chỉ đổi import; lịch sử chủ đề + cài đặt chung → `content/skill_ctx.py`.
"""Tạo video bằng skill 3D (kiểu robotics-3d-explainer): có ``scripts/build.py`` + ``scripts/engine/`` (three.js).

Quy trình: AI viết video.json → AI viết scene.js → VieNeu đọc từng CÂU → ``build.py --preview`` kiểm tra scene.js
(lỗi thì đưa lại cho AI sửa) → ``build.py --voice-dir`` dựng MP4 khớp theo độ dài giọng thật.

Không sửa ``build.py`` của skill. Bản chạy nằm ở ``workspace/skill_runtime/<tên>`` để ``node_modules`` không lẫn vào
thư mục skill và không mất khi nhập lại skill.
"""
from __future__ import annotations

import collections
import importlib.util
import json
import logging
import os
import re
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
from omnicast.media import dub
from omnicast.media import tts as core
from omnicast.media.skill_video import _write_metadata

log = logging.getLogger("omnicast.skill_3d")

MAX_SCENE_FIXES = 2
Step = Callable[[str, float], None]
Log = Callable[[str], None]

SYSTEM = "Bạn là bộ phận viết nội dung trong một hệ thống TỰ ĐỘNG tạo video. Làm đúng yêu cầu, không hỏi lại, không giải thích."

PLAN_TASK = """Hệ thống tự lo đọc giọng và render, nên bỏ qua mọi bước cài đặt, chạy lệnh, soát ảnh và gửi file trong skill.
Nhiệm vụ: làm Bước 1 (khoá 1 câu hỏi + 1 mô hình), Bước 2 (số liệu) và phần video.json của Bước 3 + Bước 3b (meta.cover).
{web}
Trả về DUY NHẤT nội dung video.json (một JSON object đúng schema trong engine-api, có meta.slug, meta.title, meta.caption,
meta.cover và scenes), không markdown, không giải thích.

Chủ đề video: {topic}{extra}"""

SCENE_TASK = """Viết scene.js cho video.json bên dưới, đúng API engine, dùng được ngay. Có đủ camera `cams` cho MỌI scene id,
có `cams.cover` và nhánh `if (S.cover)`. Sửa lại từ khối trong ví dụ thay vì viết mới khi có thể.
Trả về DUY NHẤT mã JavaScript của scene.js (bắt đầu bằng `export default function setup(E, TL)` hoặc các import/hằng cần thiết),
không markdown, không giải thích.

# video.json
{video}"""

FIX_TASK = """scene.js dưới đây chạy trong trình duyệt bị lỗi. Sửa lỗi, giữ nguyên ý đồ hình ảnh.
Trả về DUY NHẤT toàn bộ mã JavaScript đã sửa, không markdown, không giải thích.

# Lỗi
{error}

# video.json
{video}

# scene.js
{scene}"""


class SceneError(RuntimeError):
    """scene.js không chạy được trong engine (AI có thể sửa)."""


# Lỗi dùng sai engine hay gặp → gợi ý kèm theo khi nhờ AI sửa
HINTS = [
    (r"traverse is not a function", "E.fade(obj, a) chỉ dùng cho vật 3D (E.group/E.box/E.mesh…). Nhãn tạo bằng E.label "
     "KHÔNG fade được: nhãn chỉ hiện ở khung có gọi nhãn.show(a), không gọi là tự ẩn — bỏ mọi E.fade(nhãn, …)."),
    (r"Cannot read propert\w* of undefined", "Có biến/vật chưa tạo hoặc sai tên; kiểm tra mọi tên dùng trong frame() đều được "
     "tạo trong setup(), và id scene trong code trùng đúng id trong video.json."),
    (r"is not a function", "Gọi hàm không có trong engine; chỉ dùng các hàm E.* liệt kê trong engine-api.md."),
    (r"is not defined", "Dùng biến chưa khai báo; khai báo nó trong setup() hoặc lấy từ E (vd const { k, win } = E)."),
]


def clean_error(output: str) -> str:
    """Rút lỗi JavaScript + vài dòng stack từ đầu ra build.py (bỏ traceback Python), kèm gợi ý nếu là lỗi quen."""
    lines = output.splitlines()
    start = next((i for i in range(len(lines) - 1, -1, -1)
                  if re.search(r"(Error|Exception): ", lines[i]) and "Traceback" not in lines[i]), None)
    if start is None:
        text = output.strip()[-800:]
    else:
        msg = re.sub(r"^.*?Page\.evaluate: ", "", lines[start].strip())
        stack = [x.strip() for x in lines[start + 1:start + 6] if x.strip().startswith("at ")]
        text = "\n".join([msg, *stack])
    hint = next((h for pat, h in HINTS if re.search(pat, text)), "")
    return text + (f"\nGợi ý sửa: {hint}" if hint else "")


# ── Chuẩn bị môi trường chạy ───────────────────────────────────────────────────
def _run_setup(args: list[str], cwd: Path | None, what: str) -> None:
    r = subprocess.run(args, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=1200,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if r.returncode != 0:
        raise RuntimeError(f"{what} lỗi: " + (r.stderr or r.stdout).strip()[-400:])


def ensure_ready(sk: skills.Skill, log_: Log = log.info) -> Path:
    """Kiểm tra đủ công cụ TRƯỚC khi gọi AI (để không tốn lượt rồi mới báo thiếu). Trả về đường dẫn build.py."""
    if importlib.util.find_spec("playwright") is None:
        raise RuntimeError("Skill 3D cần Playwright: uv pip install --python .venv playwright")
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        raise RuntimeError("Skill 3D cần ffmpeg và ffprobe trong PATH.")
    runtime = config.WORKSPACE / "skill_runtime" / re.sub(r"[^\w.-]+", "_", sk.name)
    runtime.mkdir(parents=True, exist_ok=True)
    shutil.copytree(Path(sk.path) / "scripts", runtime, dirs_exist_ok=True,
                    ignore=shutil.ignore_patterns("node_modules", "__pycache__"))
    engine = runtime / "engine"
    if not (engine / "node_modules" / "three").is_dir():
        npm = shutil.which("npm")
        if not npm:
            raise RuntimeError("Skill 3D cần Node.js 18+ (https://nodejs.org) để cài three.js. Cài xong hãy khởi động lại tool.")
        log_("📦 Cài three.js cho skill (chỉ lần đầu)…")
        _run_setup([npm, "install", "--no-audit", "--no-fund"], engine, "npm install")
    # Đã có Chromium thì lệnh này xong ngay; chưa có thì tải về (khoảng 300 MB)
    _run_setup([sys.executable, "-m", "playwright", "install", "chromium"], None, "Cài Chromium")
    return runtime / "build.py"


# ── AI viết video.json + scene.js ──────────────────────────────────────────────
def _docs(sk: skills.Skill, *names: str) -> str:
    """Ghép tài liệu của skill. ``SKILL``, ``refs``, ``video`` (ví dụ), ``scene`` (ví dụ)."""
    folder = Path(sk.path)
    example = next(iter(sorted((folder / "examples").glob("*/video.json"))), None) if (folder / "examples").is_dir() else None
    files: list[Path] = []
    for name in names:
        if name == "SKILL":
            files.append(folder / "SKILL.md")
        elif name == "refs":
            files += sorted((folder / "references").glob("*.md"))
        elif example and name == "video":
            files.append(example)
        elif example and name == "scene":
            files.append(example.with_name("scene.js"))
    return "\n\n".join(f"# FILE {f.relative_to(folder).as_posix()}\n" + f.read_text(encoding="utf-8", errors="replace")
                       for f in files if f.is_file())


def normalize(video: dict) -> dict:
    """Kiểm tra video.json của AI; đưa về dạng build.py đọc được (slug cũng là tên file nên phải an toàn)."""
    meta = video.get("meta") if isinstance(video.get("meta"), dict) else {}
    for key in ("slug", "title", "caption", "accent", "brand", "cover"):   # AI đôi khi để ngoài meta
        if key in video and key not in meta:
            meta[key] = video[key]
    scenes = video.get("scenes")
    if not isinstance(scenes, list) or len(scenes) < 2:
        raise ValueError("AI trả về video.json thiếu cảnh.")
    for i, sc in enumerate(scenes):
        if not isinstance(sc, dict):
            raise ValueError("AI trả về video.json có cảnh không hợp lệ.")
        said = sc.get("narration")
        said = [said] if isinstance(said, str) else said
        if not isinstance(said, list) or not said or not all(isinstance(s, str) and s.strip() for s in said):
            raise ValueError("AI trả về video.json thiếu lời đọc.")
        sc["narration"] = said
        sc.setdefault("id", f"scene{i + 1}")
    slug = re.sub(r"[^a-z0-9-]+", "-", str(meta.get("slug", "")).lower()).strip("-")[:60]
    meta["slug"] = slug or "video-3d"
    meta.setdefault("title", "Video 3D")
    return {**video, "meta": meta, "scenes": scenes}


def extract_js(text: str) -> str:
    fence = re.search(r"```(?:\w+)?\s*\n(.*?)```", text, re.S)
    code = (fence.group(1) if fence else text).strip()
    if "export default" not in code:
        raise providers.AIError("AI không trả về scene.js hợp lệ (thiếu export default).")
    return code + "\n"


def plan(sk: skills.Skill, topic: str, extra: str = "", provider: str | None = None, model: str | None = None) -> dict:
    if not topic.strip():
        raise ValueError("Hãy nhập chủ đề video.")
    choice = providers.resolve(provider, model)
    web = providers.has_web(choice.provider)
    task = PLAN_TASK.format(
        web="Bạn có công cụ tra web: dùng để kiểm chứng số liệu." if web
        else "Không có công cụ tra cứu: chỉ dùng số liệu bạn chắc chắn tuyệt đối, số minh hoạ phải ghi \"minh hoạ\" trên thẻ.",
        topic=topic.strip(),
        extra=(f"\n\nYêu cầu bổ sung của người dùng (bắt buộc tuân thủ):\n{extra.strip()}" if extra.strip() else "")
        + topics.avoid_block())
    # Tài liệu đi theo prompt (stdin): dòng lệnh Windows giới hạn ~32 nghìn ký tự, không nhét được vào --system-prompt
    prompt = _docs(sk, "SKILL", "refs", "video") + "\n\n" + task
    return normalize(providers.complete_json(prompt, SYSTEM, provider=choice.provider, model=choice.model,
                                             max_tokens=16000, web=web))


def write_scene(sk: skills.Skill, video: dict, provider: str | None = None, model: str | None = None) -> str:
    prompt = _docs(sk, "refs", "scene") + "\n\n" + SCENE_TASK.format(video=json.dumps(video, ensure_ascii=False, indent=1))
    return extract_js(providers.complete(prompt, SYSTEM, provider=provider, model=model, max_tokens=32000))


def fix_scene(sk: skills.Skill, video: dict, scene: str, error: str, provider: str | None = None,
              model: str | None = None) -> str:
    prompt = _docs(sk, "refs") + "\n\n" + FIX_TASK.format(error=error, scene=scene,
                                                         video=json.dumps(video, ensure_ascii=False, indent=1))
    return extract_js(providers.complete(prompt, SYSTEM, provider=provider, model=model, max_tokens=32000))


# ── Giọng đọc ──────────────────────────────────────────────────────────────────
def speech_text(sentence: str, pron: dict) -> str:
    """Chữ đưa cho TTS: bỏ dấu ``*`` tô từ khoá, đọc số thập phân, áp bảng phát âm của skill."""
    s = re.sub(r"(\d+)\.(\d+)", r"\1 phẩy \2", sentence.replace("*", ""))
    for word, say in pron.items():
        if not word.startswith("_"):
            s = re.sub(r"(?<![\w-])" + re.escape(word) + r"(?![\w-])", say, s)
    return s


def synthesize(build_py: Path, video: dict, voices: Path, voice: str | None, step: Step, log_: Log) -> None:
    """VieNeu đọc từng câu thành 001.wav, 002.wav… đúng thứ tự cue trong SRT của build.py."""
    pron_file = build_py.with_name("pronounce.json")
    pron = json.loads(pron_file.read_text(encoding="utf-8")) if pron_file.is_file() else {}
    texts = [speech_text(s, pron) for sc in video["scenes"] for s in sc["narration"]]
    log_(f"🔊 VieNeu đọc {len(texts)} câu…")
    tts = core.get_tts()
    with gpu_lock:
        wavs = tts.infer_batch(texts, voice=voice or None, temperature=0.8, apply_watermark=True)
    voices.mkdir(parents=True, exist_ok=True)
    for i, w in enumerate(wavs, 1):
        sf.write(str(voices / f"{i:03d}.wav"), dub.trim_silence(np.asarray(w, dtype=np.float32), tts.sample_rate), tts.sample_rate)
    step("render", 0.15)


# ── Chạy build.py ──────────────────────────────────────────────────────────────
def quality_args() -> list[str]:
    """Có card NVIDIA thì render bằng GPU, nét và mượt hơn; không có thì để mặc định của skill (CPU, rất chậm)."""
    return ["--gpu", "--scale", "1", "--fps", "30"] if shutil.which("nvidia-smi") else []


def _build(build_py: Path, src: Path, out: Path, voices: Path, *flags: str,
           on_line: Callable[[str], None] = lambda s: None) -> str:
    """Chạy build.py, trả về toàn bộ đầu ra (rút gọn). Mã thoát khác 0 → ``SceneError`` kèm phần cuối đầu ra."""
    tmp = src / "_tmp"                          # --preview của build.py không tự dọn thư mục tạm (có cả node_modules)
    tmp.mkdir(parents=True, exist_ok=True)
    env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1", "PYTHONUNBUFFERED": "1",
           "TEMP": str(tmp), "TMP": str(tmp), "TMPDIR": str(tmp)}
    args = [sys.executable, str(build_py), str(src), "-o", str(out), "--voice-dir", str(voices), *quality_args(), *flags]
    tail: collections.deque[str] = collections.deque(maxlen=60)
    try:
        with subprocess.Popen(args, cwd=build_py.parent, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                              encoding="utf-8", errors="replace",
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)) as p:
            for line in p.stdout:
                tail.append(line.rstrip())
                on_line(line)
        output = "\n".join(tail)
        if p.returncode != 0:
            raise SceneError(output[-1500:])
        return output
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def page_errors(output: str) -> str:
    """Lỗi JavaScript build.py in ra sau dòng ``JS:`` (lỗi tải tài nguyên phụ như favicon thì bỏ qua)."""
    m = re.search(r"^\s*JS:\s*$(.*)", output, re.M | re.S)
    if not m:
        return ""
    lines = [x.strip() for x in m.group(1).splitlines() if x.startswith("    ") and "Failed to load resource" not in x]
    return "\n".join(lines)


def produce(sk: skills.Skill, project: Path, video: dict, scene: str, voice: str | None = None,
            fix: Callable[[str, str], str] | None = None, step: Step = lambda k, p: None, log_: Log = log.info) -> dict:
    """Từ video.json + scene.js ra MP4 trong output/. ``fix(scene, lỗi)`` để AI sửa scene.js khi preview lỗi."""
    build_py = ensure_ready(sk, log_)
    out, voices = project / "out", project / "voices"
    (project / "video.json").write_text(json.dumps(video, ensure_ascii=False, indent=2), encoding="utf-8")
    synthesize(build_py, video, voices, voice, step, log_)

    for attempt in range(MAX_SCENE_FIXES + 1):
        (project / "scene.js").write_text(scene, encoding="utf-8")
        log_("🔎 Kiểm tra mô hình 3D…")
        try:
            error = page_errors(_build(build_py, project, out, voices, "--preview"))
        except SceneError as exc:
            error = clean_error(str(exc))
        if not error:
            break
        if fix is None or attempt == MAX_SCENE_FIXES:
            raise RuntimeError(f"Mô hình 3D (scene.js) AI viết vẫn lỗi sau {attempt} lần sửa: " + error[:600])
        log_(f"🛠 scene.js lỗi, AI sửa lần {attempt + 1}…")
        scene = fix(scene, error)
    step("render", 0.25)

    log_("🎬 Đang dựng video 3D…")

    def progress(line: str) -> None:
        m = re.search(r"render (\d+)/(\d+)", line)
        if m:
            step("render", 0.25 + 0.7 * int(m.group(1)) / max(1, int(m.group(2))))
    try:
        _build(build_py, project, out, voices, on_line=progress)
    except SceneError as exc:
        raise RuntimeError("build.py của skill lỗi: " + clean_error(str(exc))[:600]) from exc
    return finish(sk, project, video, out, step)


def finish(sk: skills.Skill, project: Path, video: dict, out: Path, step: Step = lambda k, p: None) -> dict:
    """Chép MP4 vào output/ (Thư viện), ghi phụ đề cho Studio và metadata."""
    meta = video["meta"]
    mp4 = out / f"{meta['slug']}.mp4"
    if not mp4.is_file():
        raise RuntimeError("build.py chạy xong nhưng không thấy file MP4.")
    final = config.OUTPUT_DIR / f"{project.name}_{mp4.name}"
    shutil.copy2(mp4, final)
    srt = out / f"{meta['slug']}.srt"
    if srt.is_file():                           # để Studio mở được dự án (?project=)
        cues = [{"start": c.start, "end": c.end, "text": c.text} for c in dub.parse_subtitles(srt.read_text(encoding="utf-8"))]
        (project / "cues.json").write_text(json.dumps(cues, ensure_ascii=False, indent=2), encoding="utf-8")
    caption = str(meta.get("caption") or "").strip()
    metadata = _write_metadata(project, sk, {"title": meta["title"], "caption": caption, "sources": video.get("sources", [])},
                               duration_seconds=round(float(dub.probe(str(final))["duration"]), 1))
    step("render", 1.0)
    return {"project_id": project.name, "path": final, "video_ref": "output:" + final.name, "caption": caption,
            "title": metadata["title"], "duration": metadata["duration_seconds"]}


def check_provider(provider: str | None, model: str | None) -> None:
    """Skill 3D đưa ~50 nghìn ký tự tài liệu + viết vài trăm dòng JavaScript: model nhỏ chạy trên máy không kham nổi."""
    choice = providers.resolve(provider, model)
    if choice.provider in ("ollama", "mock"):
        raise ValueError(f"Skill 3D cần Claude (Claude Code gói Pro/Max hoặc Claude API) hoặc OpenAI — "
                         f"{providers.PROVIDERS[choice.provider]['name']} ({choice.model}) không đọc hết được tài liệu "
                         f"engine và không viết nổi mô hình 3D. Hãy chọn AI khác ở ô AI.")


def generate(sk: skills.Skill, topic: str, extra: str = "", provider: str | None = None, model: str | None = None,
             voice: str | None = None, step: Step = lambda k, p: None, log_: Log = log.info) -> dict:
    check_provider(provider, model)
    ensure_ready(sk, log_)
    log_(f"✍️ AI viết kịch bản theo skill {sk.name}…")
    step("plan", 0.1)
    video = plan(sk, topic, extra, provider, model)
    log_(f"📝 {video['meta']['title']} · {len(video['scenes'])} cảnh. AI đang dựng mô hình 3D…")
    step("plan", 0.5)
    project = config.projects() / f"skill_{uuid.uuid4().hex[:10]}"
    project.mkdir(parents=True)
    try:
        scene = write_scene(sk, video, provider, model)
        step("plan", 1.0)
        return produce(sk, project, video, scene, voice,
                       lambda code, err: fix_scene(sk, video, code, err, provider, model), step, log_)
    except Exception as exc:                    # dự án hỏng vẫn hiện trong "Dự án gần đây" kèm lý do
        _write_metadata(project, sk, {"title": video["meta"]["title"], "caption": video["meta"].get("caption", "")},
                        error=str(exc)[-400:])
        raise
