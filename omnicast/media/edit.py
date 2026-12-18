"""Chỉnh video thành phẩm: đổi tỉ lệ khung (9:16 ↔ 16:9), nối intro/outro của thương hiệu.

Mọi hàm ghi ra file mới (không sửa file nguồn) và encode lại để chắc chắn ghép được (cùng cỡ khung, fps, tần số mẫu).
"""
from __future__ import annotations

import subprocess
from pathlib import Path

from omnicast.media import dub

SIZES = {"9:16": (1080, 1920), "16:9": (1920, 1080), "1:1": (1080, 1080)}
MODES = ("blur", "crop", "pad")


def _run(cmd: list[str], what: str) -> None:
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if r.returncode != 0:
        raise RuntimeError(f"Không {what} được: " + r.stderr.strip()[-300:])


def frame_filter(aspect: str, mode: str = "blur") -> str:
    """Filter ffmpeg đưa khung hình bất kỳ về ``aspect``.

    blur = nền là chính video phóng to làm mờ, video gốc nằm giữa (không mất nội dung, hợp đổi dọc → ngang);
    crop = phóng to cắt giữa (đầy khung, mất mép); pad = viền đen.
    """
    if aspect not in SIZES: raise ValueError(f"Tỉ lệ khung không hỗ trợ: {aspect}")
    if mode not in MODES: raise ValueError(f"Cách đổi khung không hỗ trợ: {mode}")
    w, h = SIZES[aspect]
    if mode == "crop":
        return f"scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},setsar=1"
    if mode == "pad":
        return f"scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:black,setsar=1"
    return (f"split[o][b];[b]scale={w // 4}:{h // 4}:force_original_aspect_ratio=increase,crop={w // 4}:{h // 4},"
            f"gblur=sigma=12,eq=brightness=-0.12,scale={w}:{h}[bg];"
            f"[o]scale={w}:{h}:force_original_aspect_ratio=decrease[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2,setsar=1")


def reframe(src: str | Path, out: str | Path, aspect: str = "16:9", mode: str = "blur") -> Path:
    """Đổi tỉ lệ khung; tiếng giữ nguyên."""
    src, out = Path(src), Path(out)
    info = dub.probe(str(src))
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-filter_complex", f"[0:v]{frame_filter(aspect, mode)}[v]",
           "-map", "[v]"]
    if info["has_audio"]:
        cmd += ["-map", "0:a:0", "-c:a", "copy"]
    cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-pix_fmt", "yuv420p", "-r", "30",
            "-movflags", "+faststart", str(out)]
    _run(cmd, "đổi tỉ lệ khung")
    return out


def concat(clips: list[str | Path], out: str | Path, aspect: str = "9:16") -> Path:
    """Nối nhiều video (intro + chính + outro) về cùng khung ``aspect`` (viền mờ nếu lệch), 30 fps, tiếng 48 kHz stereo.

    Clip không có tiếng được chèn im lặng đúng độ dài để concat không lệch tiếng/hình.
    """
    clips = [Path(c) for c in clips]
    if len(clips) == 1:
        return Path(clips[0])
    if aspect not in SIZES: raise ValueError(f"Tỉ lệ khung không hỗ trợ: {aspect}")
    cmd, chains, labels = ["ffmpeg", "-y", "-loglevel", "error"], [], []
    for c in clips:
        cmd += ["-i", str(c)]
    n = len(clips)
    for i, c in enumerate(clips):
        info = dub.probe(str(c))
        chains.append(f"[{i}:v]{frame_filter(aspect, 'blur')},fps=30,format=yuv420p[v{i}]".replace("[o]", f"[o{i}]")
                      .replace("[b]", f"[b{i}]").replace("[bg]", f"[bg{i}]").replace("[fg]", f"[fg{i}]"))
        if info["has_audio"]:
            chains.append(f"[{i}:a]aresample=48000,aformat=channel_layouts=stereo[a{i}]")
        else:
            cmd += ["-f", "lavfi", "-t", f"{info['duration']:.3f}", "-i", "anullsrc=r=48000:cl=stereo"]
            chains.append(f"[{n}:a]anull[a{i}]")
            n += 1
        labels.append(f"[v{i}][a{i}]")
    chains.append(f"{''.join(labels)}concat=n={len(clips)}:v=1:a=1[v][a]")
    cmd += ["-filter_complex", ";".join(chains), "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", "veryfast",
            "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(out)]
    _run(cmd, "nối intro/outro")
    return Path(out)
