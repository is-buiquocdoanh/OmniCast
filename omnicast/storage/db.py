"""SQLite ``data/omnicast.db``. Đổi cấu trúc bảng = THÊM migration mới cuối ``MIGRATIONS`` (không sửa migration cũ)."""
from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime

from omnicast import config

# Mỗi phần tử là một migration; vị trí (bắt đầu từ 1) = PRAGMA user_version sau khi chạy.
MIGRATIONS: list[str] = [
    # 1 — khung: cài đặt chung, thương hiệu, kết nối, kênh, việc nền
    """
    CREATE TABLE settings (key TEXT PRIMARY KEY, value_json TEXT NOT NULL);
    CREATE TABLE brands (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        slug TEXT NOT NULL UNIQUE,
        name TEXT NOT NULL,
        niche TEXT NOT NULL DEFAULT '',
        language TEXT NOT NULL DEFAULT 'vi',
        profile_json TEXT NOT NULL DEFAULT '{}',
        approval TEXT NOT NULL DEFAULT 'manual' CHECK (approval IN ('manual', 'auto')),
        active INTEGER NOT NULL DEFAULT 1,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );
    CREATE TABLE connections (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        platform TEXT NOT NULL,
        account_name TEXT NOT NULL DEFAULT '',
        external_id TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'ok',
        expires_at TEXT,
        scopes TEXT NOT NULL DEFAULT '',
        note TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );
    CREATE TABLE channels (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        brand_id INTEGER REFERENCES brands(id) ON DELETE SET NULL,
        connection_id INTEGER REFERENCES connections(id) ON DELETE SET NULL,
        platform TEXT NOT NULL,
        external_id TEXT NOT NULL,
        name TEXT NOT NULL DEFAULT '',
        handle TEXT NOT NULL DEFAULT '',
        avatar_url TEXT NOT NULL DEFAULT '',
        settings_json TEXT NOT NULL DEFAULT '{}',
        active INTEGER NOT NULL DEFAULT 1,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        UNIQUE (platform, external_id)
    );
    CREATE INDEX idx_channels_brand ON channels(brand_id);
    CREATE TABLE jobs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        kind TEXT NOT NULL,
        ref_type TEXT NOT NULL DEFAULT '',
        ref_id INTEGER,
        brand_id INTEGER REFERENCES brands(id) ON DELETE SET NULL,
        status TEXT NOT NULL DEFAULT 'queued',
        progress REAL NOT NULL DEFAULT 0,
        message TEXT NOT NULL DEFAULT '',
        result_json TEXT NOT NULL DEFAULT '{}',
        error TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL,
        started_at TEXT,
        finished_at TEXT
    );
    CREATE INDEX idx_jobs_status ON jobs(status);
    """,
    # 2 — Giai đoạn 1: ngân hàng ý tưởng + nội dung gốc (biến thể theo nền tảng nằm trong contents.meta_json.variants)
    """
    CREATE TABLE ideas (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        brand_id INTEGER NOT NULL REFERENCES brands(id) ON DELETE CASCADE,
        title TEXT NOT NULL,
        norm TEXT NOT NULL,
        angle TEXT NOT NULL DEFAULT '',
        hook TEXT NOT NULL DEFAULT '',
        why TEXT NOT NULL DEFAULT '',
        source TEXT NOT NULL DEFAULT 'manual' CHECK (source IN ('ai', 'research', 'manual', 'content')),
        source_url TEXT NOT NULL DEFAULT '',
        notes TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'new' CHECK (status IN ('new', 'used', 'discarded')),
        used_content_id INTEGER,
        created_at TEXT NOT NULL,
        UNIQUE (brand_id, norm)
    );
    CREATE INDEX idx_ideas_brand ON ideas(brand_id, status);
    CREATE TABLE contents (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        brand_id INTEGER NOT NULL REFERENCES brands(id) ON DELETE CASCADE,
        idea_id INTEGER REFERENCES ideas(id) ON DELETE SET NULL,
        kind TEXT NOT NULL CHECK (kind IN ('article', 'video', 'image', 'carousel')),
        title TEXT NOT NULL DEFAULT '',
        body TEXT NOT NULL DEFAULT '',
        media_path TEXT NOT NULL DEFAULT '',
        thumb_path TEXT NOT NULL DEFAULT '',
        duration_s REAL,
        aspect TEXT NOT NULL DEFAULT '',
        engine TEXT NOT NULL DEFAULT '',
        project_dir TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'ready' CHECK (status IN ('generating', 'ready', 'failed', 'archived')),
        error TEXT NOT NULL DEFAULT '',
        meta_json TEXT NOT NULL DEFAULT '{}',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );
    CREATE INDEX idx_contents_brand ON contents(brand_id, created_at);
    """,
    # 3 — Giai đoạn 2: bài đăng (nội dung × kênh) + nhật ký từng lần đăng
    """
    CREATE TABLE posts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        content_id INTEGER REFERENCES contents(id) ON DELETE SET NULL,
        channel_id INTEGER NOT NULL REFERENCES channels(id) ON DELETE CASCADE,
        brand_id INTEGER REFERENCES brands(id) ON DELETE CASCADE,
        kind TEXT NOT NULL CHECK (kind IN ('text', 'image', 'video')),
        caption TEXT NOT NULL DEFAULT '',
        title TEXT NOT NULL DEFAULT '',
        media_path TEXT NOT NULL DEFAULT '',
        link TEXT NOT NULL DEFAULT '',
        options_json TEXT NOT NULL DEFAULT '{}',
        scheduled_at TEXT,
        status TEXT NOT NULL DEFAULT 'pending_review'
            CHECK (status IN ('draft', 'pending_review', 'scheduled', 'publishing', 'published', 'failed')),
        external_post_id TEXT NOT NULL DEFAULT '',
        external_url TEXT NOT NULL DEFAULT '',
        result_note TEXT NOT NULL DEFAULT '',
        error TEXT NOT NULL DEFAULT '',
        attempts INTEGER NOT NULL DEFAULT 0,
        origin TEXT NOT NULL DEFAULT 'manual',
        published_at TEXT,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );
    CREATE INDEX idx_posts_status_time ON posts(status, scheduled_at);
    CREATE INDEX idx_posts_brand ON posts(brand_id, scheduled_at);
    CREATE INDEX idx_posts_channel ON posts(channel_id, scheduled_at);
    CREATE TABLE post_attempts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        post_id INTEGER NOT NULL REFERENCES posts(id) ON DELETE CASCADE,
        started_at TEXT NOT NULL,
        finished_at TEXT,
        ok INTEGER,
        response_json TEXT NOT NULL DEFAULT '{}',
        error TEXT NOT NULL DEFAULT ''
    );
    """,
]


def now_iso() -> str:
    """Thời gian hiện tại theo giờ máy, có múi giờ, đến giây."""
    return datetime.now().astimezone().isoformat(timespec="seconds")


@contextmanager
def connect() -> Iterator[sqlite3.Connection]:
    """Kết nối ngắn hạn: tự commit khi xong, rollback khi lỗi."""
    path = config.db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init() -> int:
    """Chạy các migration còn thiếu. Trả về phiên bản CSDL sau cùng."""
    with connect() as conn:
        conn.execute("PRAGMA journal_mode = WAL")
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        for i, sql in enumerate(MIGRATIONS[version:], start=version + 1):
            conn.executescript("BEGIN;" + sql + f"; PRAGMA user_version = {i}; COMMIT;")
        return conn.execute("PRAGMA user_version").fetchone()[0]
