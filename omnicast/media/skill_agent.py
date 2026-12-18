# Chép từ ClipForge `studio/media/skill_agent.py` commit 545be41: chỉ đổi import; lịch sử chủ đề + cài đặt chung → `content/skill_ctx.py`.
"""Chế độ "như trên claude.ai": Claude Code tự làm theo skill — viết mô hình 3D MỚI cho chủ đề, dựng thử khung hình,
tự xem ảnh và sửa — rồi tool lo phần VieNeu đọc giọng + dựng video như thường.

Claude Code chỉ làm việc trên BẢN SAO của skill trong thư mục dự án (``workspace/projects/skill_x/skill``), chỉ được
chạy đúng lệnh ``python skill/scripts/preview.py …``. Mô hình mới dựng thành công thì được lưu lại vào skill
(đúng như SKILL.md dặn) để video sau dùng lại.
"""
from __future__ import annotations

import dataclasses
import json
import logging
import os
import shutil
import sys
import uuid
from collections.abc import Callable
from pathlib import Path

from omnicast import config
from omnicast.ai import providers
from omnicast.content import skill_ctx as topics
from omnicast.content import skills
from omnicast.media import skill_style, skill_video

log = logging.getLogger("omnicast.skill_agent")

TOOLS = ["Read", "Write", "Edit", "Glob", "Grep", "Bash", "WebSearch", "WebFetch"]
ALLOWED = ["WebSearch", "WebFetch", "Bash(python skill/scripts/preview.py:*)",
           "Bash(python -m py_compile:*)"]
TIMEOUT = 40 * 60
PARTS_PY = Path(__file__).with_name("parts3d.py")
PARTS_MD = Path(__file__).with_name("parts3d.md")
LOADER_MARK = "# ═════════ parts3d — linh kiện trông như thật (VieNeu Studio) ═════════"
LOADER = f'''

{LOADER_MARK}
_pk = HERE / "parts3d.py"
if _pk.is_file():
    exec(compile(_pk.read_text(encoding="utf-8"), str(_pk), "exec"), globals())
'''

TASK = """Bạn đang chạy trong hệ thống TỰ ĐỘNG tạo video, thư mục làm việc hiện tại là thư mục dự án.
Skill nằm ở `skill/` (bản sao riêng cho video này). Đọc `skill/SKILL.md` rồi làm ĐÚNG như skill dặn, từ Bước 1 tới
hết phần preview của Bước 4 — gồm cả việc viết mô hình 3D MỚI cho chủ đề nếu chưa có mô hình hợp.

Chủ đề video: {topic}
{extra}
Quy định của hệ thống (bắt buộc):
- Ghi kịch bản vào `video.json` (ngay trong thư mục hiện tại). Không hỏi lại người dùng. MỌI cảnh (kể cả `outro`)
  phải có `narration` — lời đọc đầy đủ, hệ thống chỉ đọc giọng trường này.
- Mô hình 3D mới: chỉ THÊM code vào cuối `skill/scripts/engine3d.py` (hàm m_… + `MODELS.update(...)` +
  `CAMS.update(...)`), không sửa/xoá mô hình có sẵn. Thêm 1 dòng mô tả vào `skill/references/3d-models.md`.
  Không sửa `skill/scripts/render.py` và `skill/scripts/parts3d.py`.
- MÔ HÌNH PHẢI TRÔNG NHƯ VẬT THẬT: đọc `skill/references/parts3d.md` và dựng mô hình mới từ thư viện linh kiện
  thật `p_*` (robot, tay máy, AMR, drone, xe, động cơ, bánh xe, bánh răng, bo mạch, Jetson/Pi, lidar, camera, pin,
  kệ kho, băng tải, server, người…) + `p_floor`/`p_shadow`; vật chưa có thì tự ghép từ `p_box`/`pk_lathe`/
  `pk_extrude` với vật liệu thật. KHÔNG dựng vật chính bằng `S.box`/`S.cyl` trơn hay khối neon trong suốt. Mỗi
  cảnh 3D nên có vật thật chuyển động (bánh quay, tay gắp, robot đi, quạt quay…) chứ không chỉ khối đứng yên.
- Preview: `python skill/scripts/preview.py video.json preview <scene:phần_trăm …>` rồi mở `preview/preview.png`
  bằng Read để soát theo QUY TẮC 4 của skill; sửa và chạy lại (thường 2–3 vòng). Lệnh `python -m py_compile …`
  cũng được phép. Mọi lệnh khác (pip, render.py, ffmpeg, edge-tts…) đều bị chặn — KHÔNG chạy render thật, hệ
  thống tự đọc giọng (VieNeu) và dựng video sau khi bạn xong.
- {web}
{brief}
Khi `video.json` và preview đã sạch, trả lời đúng một chữ: XONG.{avoid}"""

WEB = "Dùng WebSearch/WebFetch để kiểm chứng số liệu (Bước 2) và ghi nguồn vào `sources`."


def supported(sk: skills.Skill, provider: str | None, model: str | None = None) -> bool:
    """Skill có engine3d (render.py) + Claude Code → làm được như trên web."""
    if sk.engine != "render" or not sk.models3d:
        return False
    try:
        return providers.resolve(provider, model).provider == "claude_code"
    except Exception:   # noqa: BLE001
        return False


def install_parts(folder: Path) -> None:
    """Chép thư viện linh kiện mới nhất vào skill + nạp nó ở cuối engine3d.py (một lần)."""
    (folder / "references").mkdir(exist_ok=True)
    shutil.copy2(PARTS_PY, folder / "scripts" / "parts3d.py")
    shutil.copy2(PARTS_MD, folder / "references" / "parts3d.md")
    eng = folder / "scripts" / "engine3d.py"
    text = eng.read_text(encoding="utf-8")
    if LOADER_MARK not in text:
        eng.write_text(text.rstrip() + LOADER, encoding="utf-8")


def carry_models(old: Path, new: Path) -> list[str]:
    """Cập nhật skill đi kèm source code → giữ lại mô hình 3D Claude Code đã viết thêm ở bản cũ.

    Code mô hình mới luôn nằm SAU khối nạp parts3d ở cuối ``engine3d.py`` (``install_parts`` thêm khối đó trước khi
    Claude viết). Chép phần đuôi đó + dòng mô tả trong ``3d-models.md`` sang bản mới; code lỗi cú pháp → bỏ."""
    oe, ne = old / "scripts" / "engine3d.py", new / "scripts" / "engine3d.py"
    if not oe.is_file() or not ne.is_file():
        return []
    old_text = oe.read_text(encoding="utf-8")
    tail = old_text.split(LOADER, 1)[1] if LOADER in old_text else ""
    if not tail.strip():
        return []
    before = set(skills.models3d(new))
    text = ne.read_text(encoding="utf-8").rstrip() + "\n" + tail
    try:
        compile(text, str(ne), "exec")
    except SyntaxError:
        log.warning("Bỏ mô hình 3D cũ: không còn khớp skill mới")
        return []
    ne.write_text(text, encoding="utf-8")
    om, nm = old / "references" / "3d-models.md", new / "references" / "3d-models.md"
    if om.is_file() and nm.is_file():
        have = set(nm.read_text(encoding="utf-8").splitlines())
        extra = [ln for ln in om.read_text(encoding="utf-8").splitlines() if ln.strip() and ln not in have]
        if extra:
            nm.write_text(nm.read_text(encoding="utf-8").rstrip() + "\n" + "\n".join(extra) + "\n", encoding="utf-8")
    return [m for m in skills.models3d(new) if m not in before]


def _copy_skill(sk: skills.Skill, dest: Path) -> skills.Skill:
    shutil.copytree(sk.path, dest, ignore=shutil.ignore_patterns("__pycache__", "node_modules", "*.pyc"))
    install_parts(dest)
    return dataclasses.replace(sk, path=str(dest), models3d=skills.models3d(dest))


class _Progress:
    """Đổi sự kiện dùng công cụ của Claude Code thành dòng tiến độ dễ hiểu."""

    def __init__(self, log_: Callable[[str], None], step: Callable[[str, float], None]):
        self._log, self.step, self.previews, self.model_edits, self.n, self.last = log_, step, 0, 0, 0, ""

    def log(self, msg: str) -> None:
        if msg != self.last:                    # Claude sửa file liên tục → không lặp cùng một dòng
            self.last = msg
            self._log(msg)

    def __call__(self, name: str, inp: dict) -> None:
        self.n += 1
        self.step("plan", min(0.95, 0.05 + self.n * 0.02))
        path = str(inp.get("file_path") or "").replace("\\", "/")
        if name == "WebSearch":
            self.log(f"🌐 Claude tra cứu: {str(inp.get('query', ''))[:80]}")
        elif name in ("Write", "Edit") and path.endswith("engine3d.py"):
            self.model_edits += 1
            self.log("🧊 Claude viết mô hình 3D mới…" if self.model_edits == 1 else "🔧 Claude chỉnh mô hình 3D / camera…")
        elif name in ("Write", "Edit") and path.endswith("video.json"):
            self.log("📝 Claude viết kịch bản video.json…")
        elif name == "Bash" and "preview.py" in str(inp.get("command", "")):
            self.previews += 1
            self.log(f"👀 Dựng thử khung hình để soát (vòng {self.previews})…")
        elif name == "Read" and path.endswith(".png"):
            self.log("🖼️ Claude xem ảnh thử và soát lỗi…")


def _plain(text) -> str:
    return " ".join(str(text or "").replace("*", "").split()).strip(" ·")


def fill_narration(scene: dict) -> str:
    """Lời đọc dự phòng ghép từ chữ hiện trên cảnh (title, recap/bullets, question, cta…)."""
    parts = [_plain(scene.get(k)) for k in ("title", "headline", "text", "subtitle")]
    for key in ("recap", "bullets", "items", "steps"):
        for it in scene.get(key) or []:
            parts.append(_plain(it.get("text") or it.get("title") if isinstance(it, dict) else it))
    if scene.get("question"):
        parts.append(_plain(scene["question"]) + " Comment cho mình biết nhé.")
    cta = _plain(scene.get("cta")).replace("Follow", "Follow kênh để xem").replace(" · ", ". ")
    parts.append(cta)
    out = []
    for p in parts:
        if p and p not in out:
            out.append(p if p[-1] in ".?!" else p + ".")
    return " ".join(out)


def plan(sk: skills.Skill, project: Path, topic: str, extra: str = "", model: str | None = None,
         step: Callable[[str, float], None] = lambda k, p: None, log_: Callable[[str], None] = log.info) -> skills.Skill:
    """Claude Code viết video.json (+ mô hình 3D mới) trong ``project``. Trả về Skill trỏ vào bản sao đã sửa."""
    if not topic.strip():
        raise ValueError("Hãy nhập chủ đề video.")
    work = _copy_skill(sk, project / "skill")
    prompt = TASK.format(topic=topic.strip(), web=WEB, avoid=topics.avoid_block(), brief=skill_style.brief(config.projects()),
                         extra=f"\nYêu cầu bổ sung của người dùng (bắt buộc tuân thủ):\n{extra.strip()}\n" if extra.strip() else "")
    log_("🤖 Claude Code làm theo skill như trên web: nghiên cứu, viết mô hình 3D, soát khung hình (≈ 5–20 phút)…")
    run_agent(project, prompt, model, step, log_)
    return read_video(project, work, log_)


def run_agent(project: Path, prompt: str, model: str | None, step: Callable[[str, float], None],
              log_: Callable[[str], None], timeout: int = TIMEOUT) -> None:
    """Chạy Claude Code trong ``project`` (skill ở ``project/skill``), chỉ cho phép lệnh preview / py_compile."""
    # `python` trong lệnh preview phải là Python của tool (đã có pillow, numpy)
    env = {"PATH": str(Path(sys.executable).parent) + os.pathsep + os.environ.get("PATH", ""),
           "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}
    providers.run_claude_agent(prompt, project, TOOLS, ALLOWED, model=model, timeout=timeout, env_extra=env,
                               on_tool=_Progress(log_, step))


def read_video(project: Path, work: skills.Skill, log_: Callable[[str], None]) -> skills.Skill:
    """Kiểm tra ``project/video.json`` Claude Code vừa viết (bù lời đọc thiếu, bỏ mô hình không tồn tại)."""
    vj = project / "video.json"
    if not vj.is_file():
        raise ValueError("Claude Code làm xong nhưng không ghi video.json.")
    video = providers.parse_json(vj.read_text(encoding="utf-8"))
    scenes = video.get("scenes")
    if not isinstance(scenes, list) or len(scenes) < 2 or not all(isinstance(s, dict) for s in scenes):
        raise ValueError("video.json Claude Code viết thiếu cảnh.")
    missing = [i for i, s in enumerate(scenes) if not str(s.get("narration") or "").strip()]
    for i in missing:                       # Claude hay quên lời đọc ở outro → ghép từ chữ trên cảnh, không bỏ cả video
        scenes[i]["narration"] = fill_narration(scenes[i])
    if any(not s["narration"] for s in scenes) or len(missing) > max(1, len(scenes) // 3):
        raise ValueError("video.json Claude Code viết thiếu lời đọc ở nhiều cảnh.")
    if missing:
        log_(f"⚠️ {len(missing)} cảnh thiếu lời đọc ({', '.join(scenes[i].get('type', '?') for i in missing)}) — "
             "tool tự ghép lời từ chữ trên cảnh.")
    work = dataclasses.replace(work, models3d=skills.models3d(project / "skill"))
    skill_video.strip_models(video, work.models3d)
    vj.write_text(json.dumps(video, ensure_ascii=False, indent=2), encoding="utf-8")
    return work


def keep_models(original: skills.Skill, work: skills.Skill, started: float, log_: Callable[[str], None]) -> list[str]:
    """Lưu mô hình 3D mới về skill gốc (chỉ skill đã nhập vào tool, chỉ khi skill gốc không đổi trong lúc làm)."""
    new = [m for m in work.models3d if m not in original.models3d]
    if not new or original.source != "tool":
        return []
    src, dst = Path(work.path), Path(original.path)
    eng = dst / "scripts" / "engine3d.py"
    if eng.stat().st_mtime > started or any(m not in work.models3d for m in original.models3d):
        log_("⚠️ Skill gốc vừa thay đổi (hoặc bản sao thiếu mô hình cũ) — không lưu mô hình mới vào skill.")
        return []
    for rel in ("scripts/parts3d.py", "references/parts3d.md", "scripts/engine3d.py", "references/3d-models.md"):
        if (src / rel).is_file():
            shutil.copy2(src / rel, dst / rel)
    log_(f"💾 Đã lưu {len(new)} mô hình 3D mới vào skill: {', '.join(new)}")
    return new


def generate(sk: skills.Skill, topic: str, extra: str = "", model: str | None = None, voice: str | None = None,
             step: Callable[[str, float], None] = lambda k, p: None, log_: Callable[[str], None] = log.info) -> dict:
    import time
    started = time.time()
    project = config.projects() / f"skill_{uuid.uuid4().hex[:10]}"
    project.mkdir(parents=True)
    step("plan", 0.05)
    try:
        work = plan(sk, project, topic, extra, model, step, log_)
    except Exception as exc:
        skill_video._write_metadata(project, sk, {}, error=str(exc)[-400:])
        raise
    video = json.loads((project / "video.json").read_text(encoding="utf-8"))
    step("plan", 1.0)
    n3d = sum(1 for s in video["scenes"] if s.get("type") == "3d" or s.get("mode3d"))
    log_(f"📝 {video.get('title', '')} · {len(video['scenes'])} cảnh · {n3d} cảnh 3D")
    return produce_safe(sk, work, video, voice, project, started, step, log_)


def produce_safe(sk: skills.Skill, work: skills.Skill, video: dict, voice: str | None, project: Path, started: float,
                 step: Callable[[str, float], None], log_: Callable[[str], None]) -> dict:
    """Đọc giọng + dựng bằng bản sao skill (có mô hình mới). Mô hình mới lỗi khi dựng thật → dựng lại bằng skill gốc."""
    try:
        out = skill_video.produce(work, video, voice, step, log_, project=project)
    except Exception as exc:
        if "render.py" not in str(exc) or work.models3d == sk.models3d:
            raise
        # Mô hình mới viết lỗi lúc render thật → dựng lại bằng skill gốc, bỏ mô hình mới (cảnh 3D thành ảnh)
        log_(f"⚠️ Mô hình 3D mới lỗi khi dựng ({str(exc)[-160:]}) — dựng lại bằng mô hình có sẵn.")
        skill_video.strip_models(video, sk.models3d)
        (project / "video.json").write_text(json.dumps(video, ensure_ascii=False, indent=2), encoding="utf-8")
        return skill_video.render_existing(sk, project, video, project / "voices" / "voices.json", step, log_)
    keep_models(sk, work, started, log_)
    return out
