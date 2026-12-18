"""Đọc thông tin video bằng ffprobe: thời lượng, kích thước. Dùng khi đăng (Reels cần dọc 9:16, TikTok giới hạn thời lượng)."""
from __future__ import annotations

import json
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path


@dataclass
class VideoInfo:
    duration: float
    width: int
    height: int

    @property
    def vertical(self) -> bool:
        return self.height > 0 and abs(self.width / self.height - 9 / 16) <= 0.03


def probe(path: str | Path) -> VideoInfo:
    exe = shutil.which("ffprobe")
    if not exe:
        raise ValueError("Không tìm thấy ffprobe — cài ffmpeg (Windows: winget install ffmpeg; Ubuntu: sudo apt install ffmpeg)")
    r = subprocess.run([exe, "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height:format=duration",
                        "-of", "json", str(path)], capture_output=True, text=True, timeout=60,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    try:
        data = json.loads(r.stdout or "{}")
        stream = (data.get("streams") or [{}])[0]
        return VideoInfo(float(data["format"]["duration"]), int(stream["width"]), int(stream["height"]))
    except (KeyError, ValueError, TypeError) as exc:
        raise ValueError(f"Không đọc được video {Path(path).name} (file hỏng hoặc không có hình)") from exc
