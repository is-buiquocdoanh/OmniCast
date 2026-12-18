"""Đường dẫn ↔ URL và kiểm tra file người dùng gửi lên (chống path traversal). Gốc: ClipForge ``studio/files.py``.

URL tĩnh: ``/out/…`` = thư mục output (video thành phẩm), ``/work/…`` = workspace (file tải lên, bản nghe thử, dự án).
"""
from __future__ import annotations

from pathlib import Path

from omnicast import config


def url_for(p: Path) -> str:
    p = Path(p).resolve()
    work, out = config.WORKSPACE.resolve(), config.OUTPUT_DIR.resolve()
    if p.is_relative_to(work):
        return "/work/" + p.relative_to(work).as_posix()
    if p.is_relative_to(out):
        return "/out/" + p.relative_to(out).as_posix()
    raise ValueError("File nằm ngoài thư mục được phục vụ")


def upload_path(file_id: str | None) -> Path | None:
    """Mã file tải lên Studio → đường dẫn; mã lạ → LookupError (404)."""
    if not file_id:
        return None
    root = config.uploads().resolve()
    p = (root / str(file_id)).resolve()
    if p.parent != root or not p.is_file():
        raise LookupError(f"Không tìm thấy file {file_id}")
    return p
