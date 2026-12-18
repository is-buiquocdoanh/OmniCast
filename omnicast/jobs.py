"""Việc nền lưu trong bảng ``jobs``: gọi AI, dựng video, đăng bài… không chặn request.

Bản tối giản (Giai đoạn 1): mỗi việc một thread; giao diện hỏi ``/api/jobs/{id}``. Giai đoạn 4 thay bằng worker có hàng đợi,
khoá GPU và huỷ việc. Server khởi động lại → việc đang dở được đánh dấu lỗi (không tự chạy lại để tránh làm trùng).
"""
from __future__ import annotations

import json
import logging
import threading
from collections.abc import Callable
from typing import Any

from omnicast.storage import db

log = logging.getLogger("omnicast.jobs")

# Chỉ một việc dùng GPU (VieNeu, dựng 3D) tại một thời điểm — hai mô hình cùng nạp dễ hết VRAM
gpu_lock = threading.Lock()

# Test đặt False để chạy việc ngay trong thread gọi (kết quả có liền, không cần chờ)
RUN_IN_THREAD = True


class Progress:
    """Truyền cho hàm của việc để báo tiến độ: ``progress(0.5, "Đang viết bài…")``."""

    def __init__(self, job_id: int):
        self.job_id = job_id

    def __call__(self, value: float, message: str = "") -> None:
        with db.connect() as conn:
            conn.execute("UPDATE jobs SET progress = ?, message = ? WHERE id = ?",
                         (max(0.0, min(1.0, value)), message, self.job_id))


def _row(row) -> dict:
    data = dict(row)
    data["result"] = json.loads(data.pop("result_json") or "{}")
    return data


def get(job_id: int) -> dict:
    with db.connect() as conn:
        row = conn.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
    if not row: raise LookupError("Không tìm thấy việc")
    return _row(row)


def list_jobs(brand_id: int | None = None, limit: int = 50) -> list[dict]:
    sql, args = "SELECT * FROM jobs", []
    if brand_id is not None:
        sql += " WHERE brand_id = ?"; args.append(brand_id)
    with db.connect() as conn:
        return [_row(r) for r in conn.execute(sql + " ORDER BY id DESC LIMIT ?", (*args, limit))]


def _run(job_id: int, fn: Callable[[Progress], Any]) -> None:
    with db.connect() as conn:
        conn.execute("UPDATE jobs SET status = 'running', started_at = ? WHERE id = ?", (db.now_iso(), job_id))
    try:
        result = fn(Progress(job_id))
        with db.connect() as conn:
            conn.execute("UPDATE jobs SET status = 'done', progress = 1, result_json = ?, finished_at = ? WHERE id = ?",
                         (json.dumps(result if result is not None else {}, ensure_ascii=False), db.now_iso(), job_id))
    except Exception as exc:  # noqa: BLE001 — mọi lỗi phải ghi lại, không được chết lặng lẽ
        if not isinstance(exc, (ValueError, LookupError)) and type(exc).__name__ not in ("AIError", "PlatformError"):
            log.exception("Việc %s lỗi", job_id)
        with db.connect() as conn:
            conn.execute("UPDATE jobs SET status = 'failed', error = ?, finished_at = ? WHERE id = ?",
                         (str(exc) or type(exc).__name__, db.now_iso(), job_id))


def submit(kind: str, fn: Callable[[Progress], Any], brand_id: int | None = None, ref_type: str = "",
           ref_id: int | None = None, message: str = "Đang chờ…") -> dict:
    """Tạo việc và chạy nền. ``fn(progress)`` trả về dict kết quả (lưu vào ``result``)."""
    with db.connect() as conn:
        cur = conn.execute("INSERT INTO jobs (kind, ref_type, ref_id, brand_id, message, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                           (kind, ref_type, ref_id, brand_id, message, db.now_iso()))
        job_id = cur.lastrowid
    if RUN_IN_THREAD:
        threading.Thread(target=_run, args=(job_id, fn), daemon=True, name=f"job-{job_id}").start()
    else:
        _run(job_id, fn)
    return get(job_id)


def recover_interrupted() -> int:
    """Gọi khi server khởi động: việc còn queued/running là của lần chạy trước → đánh dấu lỗi."""
    with db.connect() as conn:
        return conn.execute("UPDATE jobs SET status = 'failed', error = 'Bị gián đoạn do server khởi động lại',"
                            " finished_at = ? WHERE status IN ('queued', 'running')", (db.now_iso(),)).rowcount
