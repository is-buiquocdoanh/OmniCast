"""Bộ lập lịch chạy nền: mỗi ``TICK`` giây đăng các bài đã đến giờ.

Giai đoạn 2 chỉ làm việc đăng. Giai đoạn 4 thêm chạy công thức nội dung theo khung giờ (chép phần còn lại của
ClipForge automation/scheduler.py). Chỉ MỘT server được chạy lịch (khoá file ``data/scheduler.lock``) — tránh đăng trùng
khi lỡ mở nhiều server (lỗi từng gặp ở ClipForge).
"""
from __future__ import annotations

import logging
import os
import threading
from datetime import datetime

from omnicast import config
from omnicast.publishing import service

log = logging.getLogger("omnicast.scheduler")
TICK = 30

_stop = threading.Event()
_thread: threading.Thread | None = None
_lock_fh = None
state: dict = {"active": False, "started_at": None, "last_tick": None, "last_error": None, "published": 0,
               "blocked": False}


def _acquire_lock() -> bool:
    global _lock_fh
    if _lock_fh: return True
    path = config.DATA_DIR / "scheduler.lock"
    path.parent.mkdir(parents=True, exist_ok=True)
    fh = open(path, "a+")  # noqa: SIM115 — giữ mở suốt tiến trình để giữ khoá
    try:
        fh.seek(0)
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        fh.close()
        return False
    _lock_fh = fh
    return True


def _release_lock() -> None:
    global _lock_fh
    if _lock_fh:
        _lock_fh.close()          # đóng file = nhả khoá (Windows và Linux)
        _lock_fh = None


def tick(now: datetime | None = None) -> int:
    """Một lượt: đăng bài đến giờ. Lỗi được ghi lại, KHÔNG làm chết vòng lặp."""
    try:
        n = service.run_due(now)
        state.update(last_tick=datetime.now().astimezone().isoformat(timespec="seconds"), last_error=None)
        state["published"] += n
        return n
    except Exception as exc:  # noqa: BLE001
        log.exception("Lượt lập lịch lỗi")
        state["last_error"] = str(exc)
        return 0


def _loop() -> None:
    while not _stop.is_set():
        tick()
        _stop.wait(TICK)


def start() -> bool:
    global _thread
    if _thread and _thread.is_alive(): return True
    if not _acquire_lock():
        state.update(active=False, blocked=True)
        log.warning("Server khác đang chạy bộ lập lịch — server này không tự đăng bài")
        return False
    _stop.clear()
    _thread = threading.Thread(target=_loop, daemon=True, name="scheduler")
    _thread.start()
    state.update(active=True, blocked=False, started_at=datetime.now().astimezone().isoformat(timespec="seconds"))
    return True


def stop() -> None:
    _stop.set()
    if _thread: _thread.join(timeout=5)
    _release_lock()
    state["active"] = False
