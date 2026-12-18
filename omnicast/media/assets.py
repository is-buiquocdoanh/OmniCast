"""Thư viện tài sản theo thương hiệu: logo, ảnh (slideshow), nhạc nền, intro/outro, font.

Lưu ở ``data/brands/<slug>/assets/<loại>/<tên file>`` (trong ``data/`` → không bị xoá như ``workspace/``, không commit).
Mọi tên file từ người dùng đều qua ``safe_name`` + kiểm tra nằm đúng thư mục (chống path traversal).
"""
from __future__ import annotations

import re
import unicodedata
from pathlib import Path

from omnicast import config
from omnicast.brands import service as brands

IMAGE = (".png", ".jpg", ".jpeg", ".webp")
VIDEO = (".mp4", ".mov", ".webm", ".mkv")
KINDS: dict[str, tuple[tuple[str, ...], str]] = {   # loại → (đuôi file cho phép, tên hiển thị)
    "logo": (IMAGE, "Logo"),
    "image": (IMAGE, "Ảnh cho slideshow"),
    "bgm": ((".mp3", ".wav", ".m4a", ".ogg", ".aac", ".flac"), "Nhạc nền"),
    "intro": (VIDEO, "Intro (đầu video)"),
    "outro": (VIDEO, "Outro (cuối video)"),
    "font": ((".ttf", ".otf"), "Font chữ"),
}
MAX_BYTES = 300 * 1024 * 1024


def safe_name(name: str) -> str:
    """'Nhạc nền (bản 2).MP3' → 'nhac-nen-ban-2.mp3' — chữ không dấu, không thư mục."""
    name = Path(str(name or "").replace("\\", "/")).name
    stem, ext = Path(name).stem, Path(name).suffix.lower()
    stem = unicodedata.normalize("NFKD", stem.replace("đ", "d").replace("Đ", "D")).encode("ascii", "ignore").decode()
    stem = re.sub(r"[^A-Za-z0-9]+", "-", stem).strip("-").lower()[:60] or "file"
    return stem + re.sub(r"[^a-z0-9.]", "", ext)[:6]


def _check_kind(kind: str) -> None:
    if kind not in KINDS: raise ValueError(f"Loại tài sản không hợp lệ: {kind}")


def folder(brand: dict, kind: str) -> Path:
    _check_kind(kind)
    return config.BRANDS_DIR / brand["slug"] / "assets" / kind


def path(brand: dict, kind: str, name: str) -> Path:
    """Đường dẫn tài sản có thật; tên lạ (../, thư mục…) → lỗi."""
    root = folder(brand, kind).resolve()
    p = (root / str(name)).resolve()
    if p.parent != root or not p.is_file():
        raise LookupError(f"Không thấy tài sản {kind}/{name}")
    return p


def list_assets(brand: dict, kind: str | None = None) -> list[dict]:
    out = []
    for k in ([kind] if kind else KINDS):
        d = folder(brand, k)
        if not d.is_dir():
            continue
        for f in sorted(d.iterdir()):
            if f.is_file() and f.suffix.lower() in KINDS[k][0]:
                out.append({"kind": k, "name": f.name, "size": f.stat().st_size,
                            "url": f"/api/brands/{brand['id']}/assets/{k}/{f.name}"})
    return out


def save(brand: dict, kind: str, filename: str, data: bytes) -> dict:
    _check_kind(kind)
    name = safe_name(filename)
    if Path(name).suffix not in KINDS[kind][0]:
        raise ValueError(f"{KINDS[kind][1]} chỉ nhận file {', '.join(KINDS[kind][0])}")
    if not data: raise ValueError("File rỗng")
    if len(data) > MAX_BYTES: raise ValueError("File quá lớn (tối đa 300 MB)")
    d = folder(brand, kind)
    d.mkdir(parents=True, exist_ok=True)
    target, n = d / name, 2
    while target.exists():                      # không ghi đè file cùng tên
        target, n = d / f"{Path(name).stem}-{n}{Path(name).suffix}", n + 1
    target.write_bytes(data)
    return next(a for a in list_assets(brand, kind) if a["name"] == target.name)


def delete(brand: dict, kind: str, name: str) -> None:
    path(brand, kind, name).unlink()


def first(brand: dict, kind: str, preferred: str = "") -> Path | None:
    """Tài sản dùng mặc định: tên được chọn trong hồ sơ (nếu còn), không thì file đầu tiên."""
    if preferred:
        try:
            return path(brand, kind, preferred)
        except LookupError:
            pass
    items = list_assets(brand, kind)
    return folder(brand, kind) / items[0]["name"] if items else None


def images(brand: dict) -> list[Path]:
    return [folder(brand, "image") / a["name"] for a in list_assets(brand, "image")]


def brand_by_id(brand_id: int) -> dict:
    return brands.get_brand(brand_id)
