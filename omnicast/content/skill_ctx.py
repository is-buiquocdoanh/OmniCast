"""Ngữ cảnh thương hiệu cho các engine skill chép từ ClipForge (``skill_video``, ``skill_3d``, ``skill_agent``, ``skill_style``).

ClipForge dùng lịch sử chủ đề chung (``content/topics.py``) và cài đặt chung (``automation/settings.py``). OmniCast gom
về thương hiệu đang làm video: ``with skill_ctx.use(brand): ...`` rồi gọi engine; module này cung cấp đúng các hàm
engine cần (``avoid_block``, ``record``, ``load``) để code chép sang giữ nguyên.
"""
from __future__ import annotations

import contextvars
from contextlib import contextmanager

_brand: contextvars.ContextVar[dict | None] = contextvars.ContextVar("omnicast_brand", default=None)


@contextmanager
def use(brand: dict):
    token = _brand.set(brand)
    try:
        yield brand
    finally:
        _brand.reset(token)


def current() -> dict | None:
    return _brand.get()


def avoid_block() -> str:
    """Danh sách ý tưởng/nội dung đã có của thương hiệu → AI không làm lại."""
    from omnicast.content import ideas  # nạp muộn: tránh vòng import
    brand = current()
    return ideas.avoid_block(brand["id"]) if brand else ""


def record(title: str, project_id: str) -> None:
    """ClipForge ghi lịch sử chủ đề; OmniCast đã lưu nội dung trong bảng ``contents`` nên không cần làm gì."""


def load() -> dict:
    """Thay ``automation.settings.load()``: chỉ các khoá engine skill đọc, lấy từ ``profile.video`` của thương hiệu."""
    v = ((current() or {}).get("profile") or {}).get("video") or {}
    return {"video": {"cover_intro": bool(v.get("cover_intro", True)), "skill_themes": bool(v.get("skill_themes", False))}}
