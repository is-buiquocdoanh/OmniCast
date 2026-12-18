# Chép từ ClipForge `studio/content/skills.py` commit 545be41: chỉ đổi import; lịch sử chủ đề + cài đặt chung → `content/skill_ctx.py`.
"""Claude skill (thư mục có SKILL.md) dùng để tạo video.

Tìm ở ``data/skills/`` (skill đã nhập vào tool) và ``~/.claude/skills/`` (skill Claude Code / claude.ai đồng bộ về máy).
Skill "dựng được" thuộc một trong hai kiểu:
- ``render``: có ``scripts/render.py`` kiểu robotics-tiktok-video (đọc ``video.json``, có hàm ``edge_tts_all`` để tool
  thay bằng giọng VieNeu).
- ``build3d``: có ``scripts/build.py`` + ``scripts/engine/`` kiểu robotics-3d-explainer (video.json + scene.js, three.js).
Skill khác vẫn dùng được làm hướng dẫn viết kịch bản.
"""
from __future__ import annotations

import re
import shutil
import zipfile
from dataclasses import asdict, dataclass, field
from pathlib import Path

from omnicast import config


def skills_dir() -> Path:
    return config.DATA_DIR / "skills"


# Tài liệu đọc trước (theo thứ tự); mọi file references/*.md, *.json còn lại và vài ví dụ trong references/examples/
# được thêm sau, tới khi hết ngân sách ký tự
REFERENCE_FILES = ("references/content-rules.md", "references/scene-types.md", "references/3d-models.md",
                   "references/example-video.json")
MODEL_RE = re.compile(r"MODELS(?:\s*=\s*dict\(|\.update\()([^)]*)\)")


@dataclass
class Skill:
    id: str
    name: str
    description: str
    path: str
    renderable: bool
    source: str           # "tool" | "claude"
    engine: str = ""      # "render" | "build3d" | "" (không dựng được)
    updated: float = 0.0  # lần sửa gần nhất của skill (giây epoch) — để biết đang dùng bản nào
    models3d: list[str] = field(default_factory=list)   # tên mô hình 3D có sẵn (scripts/engine3d.py), nếu có

    def as_dict(self) -> dict:
        return asdict(self)


def _frontmatter(text: str) -> dict:
    m = re.match(r"^---\s*\n(.*?)\n---", text, re.S)
    out: dict = {}
    if not m:
        return out
    key = None
    for line in m.group(1).splitlines():
        kv = re.match(r"^(\w[\w-]*):\s*(.*)$", line)
        if kv:
            key, val = kv.group(1), kv.group(2).strip().strip('"').strip("'")
            out[key] = "" if val in (">", "|") else val
        elif key and line.startswith((" ", "\t")):
            out[key] = (out[key] + " " + line.strip()).strip()
    return out


def _engine(folder: Path) -> str:
    scripts = folder / "scripts"
    render, build = scripts / "render.py", scripts / "build.py"
    if render.is_file() and "def edge_tts_all" in render.read_text(encoding="utf-8", errors="replace"):
        return "render"
    if build.is_file() and (scripts / "engine" / "index.html").is_file() \
            and "--voice-dir" in build.read_text(encoding="utf-8", errors="replace"):
        return "build3d"
    return ""


def _load(folder: Path, source: str) -> Skill | None:
    md = folder / "SKILL.md"
    if not md.is_file():
        return None
    fm = _frontmatter(md.read_text(encoding="utf-8", errors="replace"))
    engine = _engine(folder)
    name = fm.get("name") or folder.name
    files = [f for f in folder.rglob("*") if f.is_file() and "__pycache__" not in f.parts]
    return Skill(id=f"{source}:{name}", name=name, description=fm.get("description", "")[:400],
                 path=str(folder), renderable=bool(engine), source=source, engine=engine,
                 updated=max((f.stat().st_mtime for f in files), default=0.0), models3d=models3d(folder))


def models3d(folder: Path) -> list[str]:
    """Tên mô hình 3D khai báo trong scripts/engine3d.py: ``MODELS = dict(a=m_a, …)`` / ``MODELS.update(b=m_b, …)``."""
    f = folder / "scripts" / "engine3d.py"
    if not f.is_file():
        return []
    names: list[str] = []
    for block in MODEL_RE.findall(f.read_text(encoding="utf-8", errors="replace")):
        names += [n for n in re.findall(r"(\w+)\s*=", block) if n not in names]
    return names


STAMP = ".bundled"      # dấu vân tay bản đi kèm đã cài (trong data/skills/<tên>/)


def install_bundled() -> list[str]:
    """Chép skill đi kèm source code (``skills/<tên>``) vào ``data/skills``: khi chưa có, hoặc khi nội dung bản đi kèm
    đổi (cập nhật code). Bản đang cài bị thay được giữ ở ``data/skills/_cu/<tên>`` (mô hình 3D tự viết không mất)."""
    root = config.BUNDLED_SKILLS
    done: list[str] = []
    if not root.is_dir():
        return done
    for md in sorted(root.glob("*/SKILL.md")):
        src = md.parent
        stamp = _fingerprint(src)
        dest = skills_dir() / src.name
        if (dest / "SKILL.md").is_file():
            try:
                if (dest / STAMP).read_text(encoding="utf-8").strip() == stamp:
                    continue
            except OSError:
                pass
            backup = skills_dir() / "_cu" / src.name
            shutil.rmtree(backup, ignore_errors=True)
            backup.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(dest), str(backup))
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(src, dest, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "out", "_work"))
        from omnicast.media import skill_agent  # nạp muộn: tránh vòng import
        skill_agent.install_parts(dest)       # thư viện linh kiện 3D (parts3d) bản mới nhất
        backup = skills_dir() / "_cu" / src.name
        if backup.is_dir():                   # mô hình 3D Claude Code đã viết thêm ở bản cũ → giữ lại
            skill_agent.carry_models(backup, dest)
        (dest / STAMP).write_text(stamp, encoding="utf-8")
        done.append(src.name)
    return done


def _fingerprint(src: Path) -> str:
    """Băm nội dung skill đi kèm (bỏ bản sao parts3d do tool chép vào) + thư viện parts3d hiện tại."""
    import hashlib
    h = hashlib.sha1()
    from omnicast.media import skill_agent  # nạp muộn: tránh vòng import
    files = [f for f in sorted(src.rglob("*")) if f.is_file() and "__pycache__" not in f.parts
             and f.name not in ("parts3d.py", "parts3d.md")] + [skill_agent.PARTS_PY, skill_agent.PARTS_MD]
    for f in files:
        h.update(f.name.encode())
        h.update(f.read_bytes())
    return h.hexdigest()[:16]


def discover() -> list[Skill]:
    try:
        install_bundled()
    except OSError:                          # thiếu quyền ghi / ổ đầy: vẫn liệt kê skill đang có
        pass
    found: dict[str, Skill] = {}
    roots = [(skills_dir(), "tool"), (Path.home() / ".claude" / "skills", "claude")]
    for root, source in roots:
        if not root.is_dir():
            continue
        for md in sorted(root.rglob("SKILL.md")):
            if "_cu" in md.relative_to(root).parts:      # bản cũ đã thay bằng bản đi kèm source code
                continue
            sk = _load(md.parent, source)
            if sk and sk.id not in found:
                found[sk.id] = sk
    return sorted(found.values(), key=lambda s: (not s.renderable, s.source != "tool", s.name))


def get(skill_id: str) -> Skill:
    for sk in discover():
        if sk.id == skill_id or sk.name == skill_id:
            return sk
    raise ValueError(f"Không tìm thấy skill '{skill_id}'.")


def import_skill(src: str | Path) -> Skill:
    """Nhập skill từ thư mục (có SKILL.md) hoặc file .zip/.skill vào ``data/skills/<tên>``."""
    src = Path(src)
    root = skills_dir()
    root.mkdir(parents=True, exist_ok=True)
    if src.is_file() and src.suffix.lower() in (".zip", ".skill"):
        tmp = root / "_import"
        shutil.rmtree(tmp, ignore_errors=True)
        with zipfile.ZipFile(src) as z:
            for member in z.namelist():                      # chống zip-slip
                if member.startswith(("/", "\\")) or ".." in Path(member).parts:
                    raise ValueError("File zip chứa đường dẫn không hợp lệ.")
            z.extractall(tmp)
        mds = list(tmp.rglob("SKILL.md"))
        if not mds:
            shutil.rmtree(tmp, ignore_errors=True)
            raise ValueError("File zip không có SKILL.md.")
        src = mds[0].parent
    if not (src / "SKILL.md").is_file():
        raise ValueError("Thư mục skill phải có file SKILL.md.")
    sk = _load(src, "tool")
    dest = root / re.sub(r"[^\w.-]+", "_", sk.name)
    if dest.resolve() != src.resolve():
        shutil.rmtree(dest, ignore_errors=True)
        shutil.copytree(src, dest, ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "out", "_work", "node_modules"))
    shutil.rmtree(root / "_import", ignore_errors=True)
    return _load(dest, "tool")


def instructions(sk: Skill, max_chars: int = 60000, max_examples: int = 2) -> str:
    """Nội dung SKILL.md + tài liệu tham chiếu, đưa cho AI làm hướng dẫn."""
    folder = Path(sk.path)
    refs = folder / "references"
    ordered = [folder / r for r in REFERENCE_FILES]
    if refs.is_dir():
        ordered += sorted(f for f in refs.iterdir() if f.suffix in (".md", ".json"))
        if (refs / "examples").is_dir():
            ordered += sorted((refs / "examples").glob("*.json"))[:max_examples]
    text = f"# SKILL: {sk.name}\n" + (folder / "SKILL.md").read_text(encoding="utf-8", errors="replace")
    seen: set[Path] = set()
    for f in ordered:
        if not f.is_file() or f in seen:
            continue
        seen.add(f)
        part = f"\n\n# FILE {f.relative_to(folder).as_posix()}\n" + f.read_text(encoding="utf-8", errors="replace")
        if len(text) + len(part) <= max_chars:      # lấy nguyên file; không cắt giữa chừng làm hỏng JSON mẫu
            text += part
    return text
