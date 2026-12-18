"""API video: /api/videos (làm video theo thương hiệu, nhập video có sẵn, thư viện), bản khung khác, dựng lại,
tài sản thương hiệu /api/brands/{id}/assets, danh sách skill dựng video."""
from __future__ import annotations

from fastapi import APIRouter, File, Form, UploadFile
from fastapi.responses import FileResponse

from omnicast.brands import service as brands
from omnicast.content import store, video, video_plan
from omnicast.media import assets

router = APIRouter(tags=["Video"])


@router.get("/api/videos/options")
def options() -> dict:
    """Engine + skill dựng video có trên máy (skill: ``data/skills`` và ``~/.claude/skills``)."""
    from omnicast.content import skills
    try:
        found = [s.as_dict() for s in skills.discover() if s.renderable]
    except Exception as exc:   # noqa: BLE001 — thư mục skill hỏng không được làm hỏng trang
        found, err = [], str(exc)
    else:
        err = ""
    return {"engines": [{"id": k, "name": v} for k, v in video.ENGINES.items()],
            "skills": [{"id": s["id"], "name": s["name"], "engine": s["engine"], "source": s["source"],
                        "description": s["description"][:300]} for s in found], "skills_error": err,
            "asset_kinds": [{"id": k, "name": v[1], "ext": list(v[0])} for k, v in assets.KINDS.items()]}


@router.post("/api/videos")
def make_video(body: dict) -> dict:
    """Làm video (chạy nền). Trả về nội dung (đang dựng) + việc nền để hỏi tiến độ."""
    return video.start(int(body.get("brand_id") or 0), str(body.get("topic") or ""),
                       int(body["idea_id"]) if body.get("idea_id") else None, str(body.get("extra") or ""), body,
                       body.get("provider") or None, body.get("model") or None, body.get("with_variants", True))


@router.post("/api/videos/import")
def import_video(body: dict) -> dict:
    return video.import_video(int(body.get("brand_id") or 0), str(body.get("ref") or ""), str(body.get("title") or ""),
                              str(body.get("description") or ""),
                              body.get("landscape") if isinstance(body.get("landscape"), bool) else None)


@router.get("/api/videos/library")
def library() -> dict:
    return {"items": video.library()}


@router.post("/api/contents/{content_id}/renditions")
def rendition(content_id: int, body: dict) -> dict:
    return video.make_rendition(content_id, str(body.get("aspect") or "16:9"), str(body.get("mode") or "blur"))


@router.post("/api/contents/{content_id}/rerender")
def rerender(content_id: int) -> dict:
    return {"job": video.rerender(content_id)}


@router.get("/api/contents/{content_id}/cues")
def get_cues(content_id: int) -> dict:
    content = store.get(content_id)
    return video_plan.load(video_plan.project_dir(content["project_dir"]))


@router.put("/api/contents/{content_id}/cues")
def put_cues(content_id: int, body: dict) -> dict:
    return video.save_cues(content_id, body.get("cues"))


# ── Tài sản thương hiệu ──
@router.get("/api/brands/{brand_id}/assets")
def list_assets(brand_id: int, kind: str | None = None) -> dict:
    return {"items": assets.list_assets(brands.get_brand(brand_id), kind)}


@router.post("/api/brands/{brand_id}/assets")
async def upload_asset(brand_id: int, kind: str = Form(...), file: UploadFile = File(...)) -> dict:
    return assets.save(brands.get_brand(brand_id), kind, file.filename or "file", await file.read())


@router.get("/api/brands/{brand_id}/assets/{kind}/{name}")
def get_asset(brand_id: int, kind: str, name: str):
    return FileResponse(assets.path(brands.get_brand(brand_id), kind, name))


@router.delete("/api/brands/{brand_id}/assets/{kind}/{name}")
def delete_asset(brand_id: int, kind: str, name: str) -> dict:
    assets.delete(brands.get_brand(brand_id), kind, name)
    return {"ok": True}
