"""Đường dẫn và cấu hình chung. Mọi module lấy đường dẫn từ đây (đọc lúc dùng: ``config.DB_PATH``), không tự tính."""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

DATA_DIR = Path(os.environ.get("OMNICAST_DATA_DIR", ROOT / "data"))            # CSDL, log, khoá lập lịch
PRIVATE_DIR = Path(os.environ.get("OMNICAST_PRIVATE_DIR", ROOT / ".local_private"))  # API key, token OAuth (không commit)
OUTPUT_DIR = Path(os.environ.get("OMNICAST_OUTPUT_DIR", ROOT / "output"))      # video/ảnh thành phẩm
WORKSPACE = Path(os.environ.get("OMNICAST_WORKSPACE_DIR", ROOT / "workspace"))  # file tạm, dự án dựng video — xoá thoải mái khi server tắt
BRANDS_DIR = DATA_DIR / "brands"        # tài sản theo thương hiệu (logo, nhạc, intro…): data/brands/<slug>/assets/
WEB_DIR = ROOT / "web"
DOCS_DIR = ROOT / "docs"
ASSETS_DIR = ROOT / "assets"
SKILLS_DIR = ROOT / "skills"            # skill dựng video đi kèm source code (tự cài vào data/skills khi chạy)
BUNDLED_SKILLS = SKILLS_DIR
VOICES_DIR = Path(os.environ.get("OMNICAST_VOICES_DIR", ROOT / "voices"))   # giọng clone (dữ liệu giọng người thật)
# Đặt OMNICAST_TTS=mock để chạy thử giao diện/quy trình video không cần GPU và mô hình VieNeu (giọng là tiếng bíp)
TTS_ENGINE = os.environ.get("OMNICAST_TTS", "vieneu")

HOST = "127.0.0.1"
PORT = int(os.environ.get("OMNICAST_PORT", "7870"))   # ClipForge dùng 7860 → chạy song song được


def db_path() -> Path:
    return DATA_DIR / "omnicast.db"


def log_dir() -> Path:
    return DATA_DIR / "logs"


def uploads() -> Path:
    return WORKSPACE / "uploads"        # file người dùng tải lên Studio


def previews() -> Path:
    return WORKSPACE / "preview"


def samples() -> Path:
    return WORKSPACE / "samples"        # câu nghe thử từng giọng


def projects() -> Path:
    return WORKSPACE / "projects"       # dự án dựng video (kịch bản, phân cảnh, phụ đề…), mỗi dự án một thư mục


def default_bgm() -> Path:
    """Nhạc nền mặc định khi thương hiệu chưa có nhạc riêng (người dùng tự đặt file, không commit nhạc có bản quyền)."""
    return ASSETS_DIR / "bgm" / "default.mp3"


def ensure_dirs() -> None:
    for d in (DATA_DIR, log_dir(), PRIVATE_DIR, OUTPUT_DIR, WORKSPACE, BRANDS_DIR, uploads(), previews(), samples(),
              projects()):
        d.mkdir(parents=True, exist_ok=True)
