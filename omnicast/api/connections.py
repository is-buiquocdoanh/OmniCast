"""API kết nối nền tảng: app (client id/secret), OAuth, danh sách kết nối + kênh, làm mới, xoá."""
from __future__ import annotations

import html
import json

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

from omnicast.channels import service as channels
from omnicast.platforms import base, connections

router = APIRouter(prefix="/api", tags=["Kết nối"])


def redirect_base(request: Request) -> str:
    # Callback OAuth luôn về loopback 'localhost' (đúng URI khai báo trong app nền tảng), dù người dùng mở bằng 127.0.0.1
    return f"http://localhost:{request.url.port or 7870}"


@router.get("/connections")
def list_connections(request: Request) -> dict:
    return {"items": connections.list_connections(), "apps": connections.app_status(redirect_base(request))}


@router.put("/connections/apps")
def save_apps(body: dict, request: Request) -> dict:
    """``{"facebook": {"app_id", "app_secret"}, "youtube": {...}, "tiktok": {...}}`` — ô trống giữ giá trị cũ."""
    connections.save_apps(body)
    return {"apps": connections.app_status(redirect_base(request))}


@router.post("/connections/{platform}/start")
def start(platform: str, request: Request) -> dict:
    return {"url": connections.start(platform, redirect_base(request))}


def _page(platform: str, message: str, ok: bool) -> HTMLResponse:
    title = "Kết nối thành công" if ok else "Kết nối thất bại"
    data = json.dumps({"type": "oauth", "platform": platform, "ok": ok})
    return HTMLResponse(f"""<!doctype html><html lang="vi"><meta charset="utf-8"><title>{title}</title>
<meta name="viewport" content="width=device-width,initial-scale=1"><link rel="stylesheet" href="/css/app.css">
<body style="display:block"><main class="card" style="max-width:480px;margin:10vh auto">
<h2>{'✅' if ok else '⚠️'} {title}</h2><p>{html.escape(message)}</p>
<p class="muted">Quay lại OmniCast (trang Kết nối) để gán kênh vào thương hiệu.</p>
<button class="btn" onclick="window.close()">Đóng cửa sổ</button></main>
<script>if(window.opener){{window.opener.postMessage({data},"*");{'setTimeout(()=>window.close(),1500);' if ok else ''}}}</script>
</body></html>""", status_code=200 if ok else 400)


@router.get("/oauth/{platform}/callback")
def callback(platform: str, state: str = "", code: str = "", error: str = "", error_description: str = "") -> HTMLResponse:
    """Nền tảng chuyển hướng về đây sau khi người dùng đồng ý (GET, Referer của nền tảng — không kiểm Origin)."""
    if error or not code:
        return _page(platform, error_description or error or "Không nhận được mã đăng nhập", False)
    try:
        conn = connections.finish(platform, state, code)
    except (ValueError, LookupError, base.PlatformError) as exc:
        return _page(platform, str(exc), False)
    names = ", ".join(c["name"] for c in conn["channels"]) or "không có kênh nào"
    return _page(platform, f"Đã kết nối {conn['label']} '{conn['account_name']}'. Kênh: {names}.", True)


@router.post("/connections/mock")
def connect_mock() -> dict:
    """Giả lập trọn luồng OAuth (không gọi mạng) — để thử giao diện và luồng đăng."""
    adapter = base.adapter_for_connection("mock")
    return connections.save_connection("mock", adapter.oauth_callback({}, "mock-code", "", {}))


@router.post("/connections/{conn_id}/refresh")
def refresh(conn_id: int) -> dict:
    return connections.refresh(conn_id)


@router.delete("/connections/{conn_id}")
def delete(conn_id: int) -> dict:
    connections.delete(conn_id)
    return {"ok": True}


@router.get("/channels/{channel_id}/tiktok-creator")
def tiktok_creator(channel_id: int) -> dict:
    """Thông tin TikTok bắt buộc hiện trước Direct Post (tên, ảnh, mức riêng tư được phép, giới hạn thời lượng)."""
    channel = channels.get_channel(channel_id)
    if channel["platform"] != "tiktok_account": raise ValueError("Kênh này không phải TikTok")
    adapter = base.get_adapter("tiktok_account")
    return adapter.creator_info(connections.auth_for_channel(channel))
