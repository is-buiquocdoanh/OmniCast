"""API ngân hàng ý tưởng: /api/brands/{id}/ideas…, /api/ideas/{id}"""
from __future__ import annotations

from fastapi import APIRouter

from omnicast import jobs
from omnicast.brands import service as brands
from omnicast.content import ideas

router = APIRouter(prefix="/api", tags=["Ý tưởng"])


@router.get("/brands/{brand_id}/ideas")
def list_ideas(brand_id: int, status: str | None = None) -> dict:
    brands.get_brand(brand_id)
    return {"items": ideas.list_ideas(brand_id, status)}


@router.post("/brands/{brand_id}/ideas")
def add_ideas(brand_id: int, body: dict) -> dict:
    """``{"lines": "mỗi dòng một ý tưởng"}`` hoặc ``{"items": [{"title", "angle", …}]}``. Trùng y hệt thì bỏ qua."""
    items = body.get("items") or body.get("lines") or []
    added = ideas.add(brand_id, items, source="manual")
    return {"items": added, "skipped": max(0, _count(items) - len(added))}


def _count(items) -> int:
    return len([x for x in (items.splitlines() if isinstance(items, str) else items) if str(x).strip()])


@router.get("/brands/{brand_id}/ideas/check")
def check(brand_id: int, title: str) -> dict:
    """Ý tưởng / nội dung đã có giống ``title`` — để cảnh báo khi đang gõ."""
    return {"items": ideas.similar(brand_id, title)}


@router.post("/brands/{brand_id}/ideas/suggest")
def suggest(brand_id: int, body: dict) -> dict:
    """AI gợi ý ý tưởng (chạy nền) → trả ``job``; kết quả: ``job.result.items``."""
    brand = brands.get_brand(brand_id)
    count, direction = int(body.get("count") or 5), str(body.get("direction") or "")
    provider, model = body.get("provider") or None, body.get("model") or None

    def run(progress):
        progress(0.1, f"AI đang nghĩ ý tưởng cho {brand['name']}…")
        return {"items": ideas.suggest(brand_id, count, direction, provider, model)}
    return {"job": jobs.submit("ideas.suggest", run, brand_id=brand_id)}


@router.patch("/ideas/{idea_id}")
def update_idea(idea_id: int, body: dict) -> dict:
    return ideas.update(idea_id, body)


@router.delete("/ideas/{idea_id}")
def delete_idea(idea_id: int) -> dict:
    ideas.delete(idea_id)
    return {"ok": True}
