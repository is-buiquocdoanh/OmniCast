"""Bảo vệ tối thiểu: server chỉ nghe 127.0.0.1; yêu cầu ghi (POST/PUT/PATCH/DELETE) từ trang web lạ bị chặn.

GET không kiểm Origin/Referer vì callback OAuth (Facebook…) là GET có Referer của nền tảng — lỗi từng gặp ở ClipForge.
"""
from __future__ import annotations

from urllib.parse import urlparse

from fastapi import Request
from fastapi.responses import JSONResponse

LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1", "[::1]"}
UNSAFE = {"POST", "PUT", "PATCH", "DELETE"}


def _host(url: str) -> str:
    try:
        return (urlparse(url).hostname or "").lower()
    except ValueError:
        return "?"


async def origin_guard(request: Request, call_next):
    if request.method in UNSAFE:
        origin = request.headers.get("origin") or request.headers.get("referer") or ""
        if origin and _host(origin) not in LOCAL_HOSTS:
            return JSONResponse({"detail": "Yêu cầu bị chặn: không đến từ giao diện OmniCast trên máy này"}, status_code=403)
    return await call_next(request)
