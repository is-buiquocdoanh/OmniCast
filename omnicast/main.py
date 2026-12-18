"""Tạo ứng dụng FastAPI: gắn router API, phục vụ giao diện ``web/``, chuẩn bị thư mục + CSDL khi khởi động."""
from __future__ import annotations

import argparse
import logging
import threading
import webbrowser
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from omnicast import __version__, config, jobs, security
from omnicast.api import ai, brands, channels, connections, contents, errors, ideas, posts, studio, system, videos
from omnicast.api import jobs as jobs_api
from omnicast.automation import scheduler
from omnicast.publishing import service as publishing
from omnicast.storage import db

log = logging.getLogger("omnicast")


def create_app(run_scheduler: bool = True) -> FastAPI:
    @asynccontextmanager
    async def lifespan(_: FastAPI):
        config.ensure_dirs()
        version = db.init()
        if n := jobs.recover_interrupted():
            log.warning("%s việc nền dở dang từ lần chạy trước — đã đánh dấu lỗi", n)
        if n := publishing.recover_stuck():
            log.warning("%s bài đang đăng dở khi server tắt — đã chuyển sang lỗi", n)
        log.info("OmniCast %s — CSDL phiên bản %s tại %s", __version__, version, config.db_path())
        if run_scheduler:
            scheduler.start()
        yield
        if run_scheduler:
            scheduler.stop()

    app = FastAPI(title="OmniCast", version=__version__, lifespan=lifespan)
    app.middleware("http")(security.origin_guard)
    errors.install(app)
    for module in (system, ai, brands, channels, connections, ideas, videos, contents, posts, studio, jobs_api):
        app.include_router(module.router)
    # File sinh ra: video thành phẩm (/out) và workspace (file tải lên Studio, bản nghe thử, dự án video) — chỉ localhost
    config.ensure_dirs()
    app.mount("/out", StaticFiles(directory=config.OUTPUT_DIR, check_dir=False), name="out")
    app.mount("/work", StaticFiles(directory=config.WORKSPACE, check_dir=False), name="work")
    # Giao diện phải gắn SAU router API để /api/... không bị StaticFiles nuốt
    app.mount("/", StaticFiles(directory=config.WEB_DIR, html=True), name="web")
    return app


def run() -> None:
    parser = argparse.ArgumentParser(description="Chạy server OmniCast")
    parser.add_argument("--port", type=int, default=config.PORT)
    parser.add_argument("--no-browser", action="store_true", help="không tự mở trình duyệt")
    parser.add_argument("--no-scheduler", action="store_true", help="không chạy bộ lập lịch (không tự đăng bài)")
    args = parser.parse_args()

    import uvicorn

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    url = f"http://{config.HOST}:{args.port}"
    if not args.no_browser:
        threading.Timer(1.5, webbrowser.open, (url,)).start()
    print(f"OmniCast đang chạy: {url}  (Ctrl+C để dừng)")
    uvicorn.run(create_app(run_scheduler=not args.no_scheduler), host=config.HOST, port=args.port, log_level="warning")
