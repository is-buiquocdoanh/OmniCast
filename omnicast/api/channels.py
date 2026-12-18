"""API kênh: /api/channels (kết nối OAuth thật đến ở Giai đoạn 2)."""
from __future__ import annotations

from fastapi import APIRouter

from omnicast.brands.service import slugify
from omnicast.channels import service
from omnicast.platforms import base

router = APIRouter(prefix="/api/channels", tags=["Kênh"])


@router.get("")
def list_channels(brand_id: int | None = None, unassigned: bool = False) -> dict:
    return {"items": service.list_channels(brand_id=brand_id, unassigned=unassigned)}


@router.post("/mock")
def add_mock_channel(body: dict) -> dict:
    """Thêm kênh giả lập để thử giao diện/luồng đăng khi chưa kết nối tài khoản thật."""
    name = (body.get("name") or "").strip() or "Kênh thử"
    info = base.ChannelInfo("mock", body.get("external_id") or "mock-" + slugify(name), name, body.get("handle", ""))
    return service.upsert_channel(info, brand_id=body.get("brand_id"))


@router.patch("/{channel_id}")
def update_channel(channel_id: int, body: dict) -> dict:
    """``brand_id`` (null = bỏ gán) và/hoặc ``settings`` (giờ đăng, quyền riêng tư YouTube, chế độ TikTok)."""
    if "brand_id" not in body and "settings" not in body: raise ValueError("Thiếu brand_id hoặc settings")
    channel = service.assign(channel_id, body["brand_id"]) if "brand_id" in body else service.get_channel(channel_id)
    if "settings" in body:
        channel = service.update_settings(channel_id, body["settings"])
    return channel


@router.delete("/{channel_id}")
def delete_channel(channel_id: int) -> dict:
    service.delete_channel(channel_id)
    return {"ok": True}
