"""Đổi lỗi nghiệp vụ → HTTP: ValueError → 400, LookupError → 404, AIError/PlatformError → 502, RuntimeError → 500."""
from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from omnicast.ai.providers import AIError
from omnicast.platforms.base import PlatformError


def install(app: FastAPI) -> None:
    @app.exception_handler(ValueError)
    async def _bad(_: Request, exc: ValueError):
        return JSONResponse({"detail": str(exc)}, status_code=400)

    @app.exception_handler(LookupError)
    async def _missing(_: Request, exc: LookupError):
        return JSONResponse({"detail": str(exc)}, status_code=404)

    @app.exception_handler(AIError)
    async def _ai(_: Request, exc: AIError):
        return JSONResponse({"detail": str(exc)}, status_code=502)

    @app.exception_handler(PlatformError)
    async def _platform(_: Request, exc: PlatformError):
        return JSONResponse({"detail": str(exc), "code": exc.code}, status_code=502)

    @app.exception_handler(RuntimeError)
    async def _runtime(_: Request, exc: RuntimeError):
        # FFmpeg / VieNeu / skill lỗi: thông điệp đã là tiếng Việt, trả nguyên cho giao diện hiện
        return JSONResponse({"detail": str(exc) or type(exc).__name__}, status_code=500)
