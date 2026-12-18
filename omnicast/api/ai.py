"""API cài đặt AI: /api/ai — không bao giờ trả API key về giao diện."""
from __future__ import annotations

from fastapi import APIRouter

from omnicast.ai import providers

router = APIRouter(prefix="/api/ai", tags=["AI"])


@router.get("")
def status() -> dict:
    return providers.public_status()


@router.put("")
def save(body: dict) -> dict:
    """Ô API key để trống = giữ key cũ."""
    return providers.save_config(body)


@router.post("/test")
def test(body: dict) -> dict:
    """Gọi thử một câu ngắn (chạy đồng bộ: mock/API vài giây; Claude Code ~5–15 giây)."""
    try:
        text = providers.complete("Trả lời đúng một câu ngắn bằng tiếng Việt: bạn là ai?",
                                  provider=body.get("provider") or None, model=body.get("model") or None, max_tokens=200)
    except providers.AIError as exc:
        return {"ok": False, "error": str(exc)}
    return {"ok": True, "reply": text.strip()[:500]}
