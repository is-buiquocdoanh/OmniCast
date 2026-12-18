"""Ghép nhạc nền vào video vừa dựng, theo hồ sơ thương hiệu (``profile.video``: ``bgm_enabled``, ``bgm``, ``bgm_volume``).

Gốc: ClipForge ``studio/media/bgm.py`` (545be41) — cấu hình chung ``data/automation.json`` → cấu hình riêng từng thương hiệu.
Nhạc lấy từ tài sản ``bgm`` của thương hiệu (tên chọn trong hồ sơ, không thì file đầu tiên), không có thì
``assets/bgm/default.mp3`` nếu người dùng đặt. Nhạc lặp cho đủ dài, vào nhẹ 1 s, tắt dần 2,5 s cuối, nằm dưới giọng đọc.
"""
from __future__ import annotations

import logging
import os
import subprocess
from collections.abc import Callable
from pathlib import Path

from omnicast import config
from omnicast.media import assets, dub

log = logging.getLogger("omnicast.bgm")
FADE_IN, FADE_OUT = 1.0, 2.5
DEFAULT_VOLUME = 0.12


def resolve(brand: dict, override: bool | None = None) -> dict | None:
    """``{"file": Path, "volume": float}`` hoặc None (tắt / không có nhạc). ``override`` (từ giao diện) thắng hồ sơ."""
    v = brand.get("profile", {}).get("video") or {}
    enabled = v.get("bgm_enabled", True) if override is None else override
    if not enabled:
        return None
    music = assets.first(brand, "bgm", str(v.get("bgm") or ""))
    if not music and config.default_bgm().is_file():
        music = config.default_bgm()
    if not music:
        return None
    try:
        volume = float(v.get("bgm_volume", DEFAULT_VOLUME))
    except (TypeError, ValueError):
        volume = DEFAULT_VOLUME
    return {"file": music, "volume": max(0.0, min(1.0, volume))}


def mix(video: str | Path, music: str | Path, volume: float = DEFAULT_VOLUME) -> None:
    """Trộn nhạc nền vào ``video`` (ghi đè file). Hình giữ nguyên (copy), chỉ mã hoá lại tiếng."""
    video, music = Path(video), Path(music)
    if not music.is_file():
        raise FileNotFoundError(f"Không thấy file nhạc nền: {music}")
    info = dub.probe(str(video))
    dur = info["duration"]
    fade = f"afade=t=in:d={FADE_IN},afade=t=out:st={max(0.0, dur - FADE_OUT):.2f}:d={FADE_OUT}"
    music_chain = f"[1:a]volume={max(0.0, min(1.0, volume)):.3f},{fade},atrim=0:{dur:.2f}[m]"
    if info["has_audio"]:
        # normalize=0: giữ nguyên âm lượng giọng đọc (amix mặc định chia nhỏ từng nguồn)
        graph = f"{music_chain};[0:a][m]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[a]"
    else:
        graph = music_chain.replace("[m]", "[a]")
    tmp = video.with_name(video.stem + ".bgm_tmp" + video.suffix)
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", str(video), "-stream_loop", "-1", "-i", str(music),
           "-filter_complex", graph, "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
           "-t", f"{dur:.2f}", "-movflags", "+faststart", str(tmp)]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if r.returncode != 0 or not tmp.is_file():
        tmp.unlink(missing_ok=True)
        raise RuntimeError("ffmpeg ghép nhạc nền lỗi: " + r.stderr.strip()[-300:])
    os.replace(tmp, video)


def apply(video: str | Path, brand: dict, override: bool | None = None,
          log_: Callable[[str], None] = log.info) -> str:
    """Ghép nhạc nền theo hồ sơ. Lỗi nhạc nền không làm hỏng video (chỉ báo). Trả về tên file nhạc đã ghép ('' nếu không)."""
    cfg = resolve(brand, override)
    if not cfg:
        return ""
    try:
        log_(f"🎵 Ghép nhạc nền: {cfg['file'].name}")
        mix(video, cfg["file"], cfg["volume"])
        return cfg["file"].name
    except Exception as exc:   # noqa: BLE001 — video vẫn dùng được khi không có nhạc
        log_(f"⚠️ Không ghép được nhạc nền ({exc}) — video giữ nguyên.")
        return ""
