"""API bài đăng: tạo từ nội dung, sửa, duyệt, đăng ngay, lịch."""
from __future__ import annotations

from fastapi import APIRouter

from omnicast.channels import service as channels
from omnicast.content import store
from omnicast.publishing import service

router = APIRouter(prefix="/api", tags=["Bài đăng"])


@router.get("/posts")
def list_posts(brand_id: int | None = None, channel_id: int | None = None, status: str | None = None,
               start: str | None = None, end: str | None = None, content_id: int | None = None) -> dict:
    statuses = status.split(",") if status else None
    return {"items": service.list_posts(brand_id, channel_id, statuses, start, end, content_id)}


@router.get("/contents/{content_id}/targets")
def targets(content_id: int) -> dict:
    """Kênh của thương hiệu + có đăng được nội dung này không (vd YouTube không nhận bài chữ)."""
    content = store.get(content_id)
    kind = service.CONTENT_TO_POST_KIND[content["kind"]]
    out = []
    for ch in channels.list_channels(brand_id=content["brand_id"]):
        reason = service.check_channel(ch, kind)
        out.append({**ch, "ok": not reason, "reason": reason, "next_slot": service.next_slot(ch) if not reason else None})
    return {"items": out}


@router.post("/contents/{content_id}/posts")
def create_posts(content_id: int, body: dict) -> dict:
    """``{"channel_ids": [...], "scheduled_at": ISO có múi giờ | null (khung giờ kế tiếp của từng kênh)}``"""
    return {"items": service.create_from_content(content_id, body.get("channel_ids") or [], body.get("scheduled_at"),
                                                 body.get("options"))}


@router.get("/posts/{post_id}")
def get_post(post_id: int) -> dict:
    return {**service.get(post_id), "attempts": service.attempts(post_id)}


@router.patch("/posts/{post_id}")
def update_post(post_id: int, body: dict) -> dict:
    return service.update(post_id, body)


@router.post("/posts/{post_id}/approve")
def approve(post_id: int, body: dict | None = None) -> dict:
    return service.approve(post_id, (body or {}).get("scheduled_at"))


@router.post("/posts/{post_id}/unapprove")
def unapprove(post_id: int) -> dict:
    return service.unapprove(post_id)


@router.post("/posts/{post_id}/publish")
def publish(post_id: int, body: dict | None = None) -> dict:
    """Đăng ngay (bài phải ở 'đã lên lịch' hoặc 'lỗi'). Bài chờ duyệt: duyệt rồi đăng.
    TikTok đăng thẳng: ``{"confirm": {"privacy": "SELF_ONLY"}}`` — người dùng tự chọn, xác nhận từng bài."""
    body = body or {}
    post = service.get(post_id)
    if post["status"] == "pending_review":
        service.approve(post_id)
    return service.publish_now(post_id, body.get("confirm"))


@router.delete("/posts/{post_id}")
def delete(post_id: int) -> dict:
    service.delete(post_id)
    return {"ok": True}
