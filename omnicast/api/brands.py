"""API thương hiệu: /api/brands"""
from __future__ import annotations

from fastapi import APIRouter

from omnicast.brands import service

router = APIRouter(prefix="/api/brands", tags=["Thương hiệu"])


@router.get("")
def list_brands() -> dict:
    return {"items": service.list_brands()}


@router.post("")
def create_brand(body: dict) -> dict:
    return service.create_brand(
        name=body.get("name", ""), niche=body.get("niche", ""), language=body.get("language", "vi"),
        profile=body.get("profile"), approval=body.get("approval", "manual"),
    )


@router.get("/{brand_id}")
def get_brand(brand_id: int) -> dict:
    return service.get_brand(brand_id)


@router.patch("/{brand_id}")
def update_brand(brand_id: int, body: dict) -> dict:
    return service.update_brand(brand_id, body)


@router.delete("/{brand_id}")
def delete_brand(brand_id: int) -> dict:
    service.delete_brand(brand_id)
    return {"ok": True}
