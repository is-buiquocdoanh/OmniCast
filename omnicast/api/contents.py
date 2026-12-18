"""API nội dung: /api/contents — tạo bài viết bằng AI, sửa, biến thể theo nền tảng."""
from __future__ import annotations

from fastapi import APIRouter

from omnicast import jobs
from omnicast.brands import service as brands
from omnicast.content import article, store, variants

router = APIRouter(prefix="/api/contents", tags=["Nội dung"])


@router.get("")
def list_contents(brand_id: int | None = None, kind: str | None = None) -> dict:
    return {"items": store.list_contents(brand_id, kind)}


@router.get("/{content_id}")
def get_content(content_id: int) -> dict:
    return store.get(content_id)


@router.post("/article")
def write_article(body: dict) -> dict:
    """Viết bài bằng AI (chạy nền). ``with_variants`` (mặc định bật): viết luôn biến thể cho các nền tảng."""
    brand = brands.get_brand(int(body.get("brand_id") or 0))
    idea_id = int(body["idea_id"]) if body.get("idea_id") else None
    topic, extra, length = str(body.get("topic") or ""), str(body.get("extra") or ""), str(body.get("length") or "medium")
    if not topic.strip() and not idea_id: raise ValueError("Hãy nhập chủ đề hoặc chọn một ý tưởng")
    provider, model = body.get("provider") or None, body.get("model") or None
    with_variants = body.get("with_variants", True)

    def run(progress):
        progress(0.1, "AI đang viết bài…")
        content = article.write(brand["id"], topic, idea_id, extra, length, provider, model)
        if with_variants:
            progress(0.6, "Đang viết biến thể cho từng nền tảng…")
            try:
                content = variants.generate(content["id"], provider=provider, model=model)
            except Exception as exc:   # noqa: BLE001 — bài đã có; biến thể lỗi thì dùng bản cắt ghép và báo
                content = variants.generate(content["id"], use_ai=False)
                warn = [*content["meta"].get("warnings", []), f"Biến thể AI lỗi, đã dùng bản cắt ghép: {exc}"]
                content = store.update(content["id"], {"meta": {"warnings": warn}})
        return {"content_id": content["id"], "title": content["title"]}
    return {"job": jobs.submit("content.article", run, brand_id=brand["id"])}


@router.post("/{content_id}/variants")
def make_variants(content_id: int, body: dict) -> dict:
    """``use_ai`` false → cắt ghép ngay (đồng bộ); true → AI viết (chạy nền)."""
    platforms = body.get("platforms") or None
    if not body.get("use_ai", True):
        return {"content": variants.generate(content_id, platforms, use_ai=False)}
    content = store.get(content_id)

    def run(progress):
        progress(0.1, "AI đang viết biến thể…")
        variants.generate(content_id, platforms, provider=body.get("provider") or None, model=body.get("model") or None)
        return {"content_id": content_id}
    return {"job": jobs.submit("content.variants", run, brand_id=content["brand_id"], ref_type="content", ref_id=content_id)}


@router.patch("/{content_id}")
def update_content(content_id: int, body: dict) -> dict:
    """Sửa ``title``, ``body``, ``variants`` (thay cả bộ biến thể do người dùng sửa tay)."""
    changes = {k: body[k] for k in ("title", "body", "status") if k in body}
    if "variants" in body:
        content = store.get(content_id)
        brand = brands.get_brand(content["brand_id"])
        if not isinstance(body["variants"], dict): raise ValueError("variants phải là đối tượng JSON")
        changes["meta"] = {"variants": {p: variants.fit(p, v, brand) for p, v in body["variants"].items()
                                        if p in variants.PLATFORMS and isinstance(v, dict)}}
    return store.update(content_id, changes)


@router.delete("/{content_id}")
def delete_content(content_id: int) -> dict:
    store.delete(content_id)
    return {"ok": True}
