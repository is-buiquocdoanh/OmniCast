"""Dựng các cảnh motion graphics dọc 9:16 từ phân cảnh bằng Pillow + FFmpeg (engine ``builtin`` và ``slideshow``).

Gốc: ClipForge ``studio/media/render.py`` (545be41). OmniCast thêm ``Theme`` theo thương hiệu (màu, tên, logo, font),
chế độ ảnh (cảnh có ``image`` → ảnh tràn khung + chữ trên nền tối = slideshow) và ``thumbnail`` (ảnh bìa dọc/ngang).
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

W, H, FPS = 720, 1280, 30
VISUALS = ("robot", "chip", "chart", "network", "idea", "check", "heart", "quote", "abstract")


def _rgb(value: str | tuple | None, default: tuple[int, int, int]) -> tuple[int, int, int]:
    if isinstance(value, tuple):
        return value
    m = re.fullmatch(r"#?([0-9a-fA-F]{6})", str(value or "").strip())
    return tuple(int(m.group(1)[i:i + 2], 16) for i in (0, 2, 4)) if m else default


@dataclass
class Theme:
    """Giao diện video của một thương hiệu (``profile.video.colors`` + tài sản logo/font)."""
    bg1: tuple = (9, 18, 35)
    bg2: tuple = (16, 48, 66)
    accent: tuple = (43, 212, 209)
    text: tuple = (246, 250, 252)
    muted: tuple = (173, 202, 214)
    label: str = "OMNICAST"
    logo: Path | None = None
    font: Path | None = None
    font_bold: Path | None = None
    extra: dict = field(default_factory=dict)

    @classmethod
    def from_brand(cls, brand: dict, logo: Path | None = None, font: Path | None = None) -> Theme:
        c = (brand.get("profile", {}).get("video") or {}).get("colors") or {}
        base = cls()
        return cls(bg1=_rgb(c.get("bg1"), base.bg1), bg2=_rgb(c.get("bg2"), base.bg2),
                   accent=_rgb(c.get("accent"), base.accent), text=_rgb(c.get("text"), base.text),
                   muted=_rgb(c.get("muted"), base.muted), label=str(brand.get("name") or base.label).upper()[:40],
                   logo=logo, font=font, font_bold=font)


def _font(size: int, bold: bool = False, theme: Theme | None = None):
    custom = (theme.font_bold if bold else theme.font) if theme else None
    if os.name == "nt":
        choices = ([r"C:\Windows\Fonts\seguisb.ttf", r"C:\Windows\Fonts\arialbd.ttf"] if bold else
                   [r"C:\Windows\Fonts\segoeui.ttf", r"C:\Windows\Fonts\arial.ttf"])
    else:
        choices = (["/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]
                   if bold else
                   ["/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"])
    for name in ([str(custom)] if custom else []) + choices:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    return ImageFont.load_default(size)


def _wrap(draw: ImageDraw.ImageDraw, text: str, font, width: int) -> list[str]:
    out = []
    for paragraph in str(text).splitlines() or [""]:
        words, line = paragraph.split(), ""
        for word in words:
            candidate = f"{line} {word}".strip()
            if line and draw.textbbox((0, 0), candidate, font=font)[2] > width:
                out.append(line)
                line = word
            else:
                line = candidate
        out.append(line)
    return out


def _text_block(draw, text: str, box, font, fill, gap=14, max_lines=4):
    x, y, width = box
    lines = _wrap(draw, text, font, width)[:max_lines]
    for line in lines:
        draw.text((x, y), line, font=font, fill=fill)
        y += font.size + gap
    return y


def _draw_visual(draw, kind: str, cx: int, cy: int, color: tuple[int, int, int], white=(221, 238, 247)):
    """Minh hoạ vector đơn giản; mỗi biểu tượng vẽ bằng hình cơ bản (không cần ảnh)."""
    if kind == "robot":
        draw.rounded_rectangle((cx-72, cy+30, cx+72, cy+65), radius=12, outline=color, width=8)
        draw.line((cx-52, cy+28, cx-28, cy-25, cx+22, cy-45, cx+48, cy-88), fill=white, width=14, joint="curve")
        for x, y in [(cx-28, cy-25), (cx+22, cy-45), (cx+48, cy-88)]:
            draw.ellipse((x-14, y-14, x+14, y+14), fill=color, outline=white, width=4)
        draw.line((cx+48, cy-88, cx+82, cy-108), fill=color, width=10)
        draw.line((cx+48, cy-88, cx+80, cy-68), fill=color, width=10)
    elif kind == "chip":
        draw.rounded_rectangle((cx-90, cy-85, cx+90, cy+85), radius=22, outline=color, width=8)
        draw.rounded_rectangle((cx-52, cy-48, cx+52, cy+48), radius=14, outline=white, width=5)
        for sign in (-1, 1):
            for pos in (-55, 0, 55):
                draw.line((cx + sign*90, cy+pos, cx+sign*120, cy+pos), fill=color, width=7)
                draw.line((cx+pos, cy+sign*85, cx+pos, cy+sign*115), fill=color, width=7)
    elif kind == "chart":
        draw.line((cx-115, cy+92, cx-115, cy-85, cx+120, cy-85), fill=white, width=6)
        pts = [(cx-92, cy+55), (cx-42, cy+4), (cx+10, cy+28), (cx+70, cy-52), (cx+112, cy-68)]
        draw.line(pts, fill=color, width=12, joint="curve")
        for x, y in pts:
            draw.ellipse((x-10, y-10, x+10, y+10), fill=white)
    elif kind == "network":
        pts = [(cx, cy-95), (cx-88, cy-20), (cx+88, cy-20), (cx-60, cy+85), (cx+60, cy+85)]
        for i, a in enumerate(pts):
            for b in pts[i+1:]:
                draw.line((*a, *b), fill=(68, 100, 128), width=4)
        for x, y in pts:
            draw.ellipse((x-18, y-18, x+18, y+18), fill=color, outline=white, width=4)
    elif kind == "idea":        # bóng đèn
        draw.ellipse((cx-70, cy-110, cx+70, cy+30), outline=color, width=9)
        draw.rounded_rectangle((cx-38, cy+28, cx+38, cy+80), radius=8, outline=white, width=7)
        draw.line((cx-30, cy+52, cx+30, cy+52), fill=white, width=5)
        for dx, dy in ((-115, -40), (115, -40), (0, -150), (-90, -120), (90, -120)):
            draw.line((cx+dx*0.8, cy+dy*0.8, cx+dx, cy+dy), fill=color, width=7)
    elif kind == "check":       # danh sách việc
        for i, y in enumerate((cy-70, cy, cy+70)):
            draw.rounded_rectangle((cx-110, y-22, cx-66, y+22), radius=8, outline=white, width=5)
            if i < 2:
                draw.line((cx-102, y, cx-90, y+12, cx-70, y-16), fill=color, width=7)
            draw.rounded_rectangle((cx-46, y-8, cx+110, y+8), radius=8, fill=color if i < 2 else (68, 100, 128))
    elif kind == "heart":
        draw.ellipse((cx-95, cy-80, cx+5, cy+20), fill=color)
        draw.ellipse((cx-5, cy-80, cx+95, cy+20), fill=color)
        draw.polygon([(cx-92, cy-10), (cx+92, cy-10), (cx, cy+100)], fill=color)
    elif kind == "quote":
        f = _font(260, True)
        draw.text((cx-120, cy-170), "“", font=f, fill=color)
        draw.line((cx-100, cy+80, cx+100, cy+80), fill=white, width=6)
    else:
        draw.ellipse((cx-70, cy-70, cx+70, cy+70), outline=color, width=8)
        draw.ellipse((cx-36, cy-36, cx+36, cy+36), outline=white, width=6)
        draw.line((cx, cy-118, cx, cy-70), fill=color, width=8)
        draw.line((cx+70, cy, cx+118, cy), fill=color, width=8)
        draw.line((cx, cy+70, cx, cy+118), fill=color, width=8)
        draw.line((cx-118, cy, cx-70, cy), fill=color, width=8)


def _gradient(size: tuple[int, int], a: tuple, b: tuple) -> Image.Image:
    w, h = size
    image = Image.new("RGB", size)
    draw = ImageDraw.Draw(image)
    for y in range(h):
        t = y / max(1, h - 1)
        draw.line((0, y, w, y), fill=tuple(round(a[k] * (1 - t) + b[k] * t) for k in range(3)))
    return image


def _mix(a: tuple, b: tuple, t: float) -> tuple:
    return tuple(round(a[k] * (1 - t) + b[k] * t) for k in range(3))


def _paste_logo(image: Image.Image, logo: Path | None, width: int, xy: tuple[int, int]) -> None:
    if not logo:
        return
    try:
        with Image.open(logo) as im:
            im = im.convert("RGBA")
            im.thumbnail((width, width))
            image.paste(im, xy, im)
    except OSError:
        pass   # logo hỏng không làm hỏng video


def _cover_fit(path: Path, size: tuple[int, int]) -> Image.Image | None:
    try:
        with Image.open(path) as im:
            return ImageOps.fit(ImageOps.exif_transpose(im).convert("RGB"), size, Image.LANCZOS)
    except OSError:
        return None


def _render_card(scene: dict[str, Any], index: int, count: int, path: Path, theme: Theme):
    photo = _cover_fit(Path(scene["image"]), (W, H)) if scene.get("image") else None
    if photo:   # slideshow: ảnh tràn khung, nửa dưới tối dần để đọc chữ
        image = photo
        shade = Image.new("L", (1, H))
        for y in range(H):
            shade.putpixel((0, y), int(235 * max(0.0, (y / H - 0.35) / 0.65) ** 1.2))
        dark = Image.new("RGB", (W, H), _mix(theme.bg1, (0, 0, 0), 0.5))
        image = Image.composite(dark, image, shade.resize((W, H)))
    else:
        image = _gradient((W, H), theme.bg1, theme.bg2)
    draw = ImageDraw.Draw(image)
    accent = theme.accent
    if not photo:
        draw.ellipse((W-250, -130, W+120, 240), fill=_mix(theme.bg2, accent, 0.18))
        draw.ellipse((-180, H-240, 170, H+110), fill=_mix(theme.bg2, accent, 0.10))
    draw.rounded_rectangle((48, 50, W-48, 66), radius=8, fill=_mix(theme.bg2, theme.text, 0.2))
    draw.rounded_rectangle((48, 50, 48 + round((W-96)*(index+1)/count), 66), radius=8, fill=accent)
    draw.text((52, 92), theme.label, font=_font(22, True, theme), fill=theme.muted)
    _paste_logo(image, theme.logo, 96, (W - 48 - 96, 84))
    title = str(scene.get("visual_title") or scene.get("visual") or f"Ý tưởng {index+1}")
    body = str(scene.get("visual_body") or "")
    if photo:
        y = _text_block(draw, title, (58, 820, W-116), _font(50, True, theme), theme.text, gap=8, max_lines=3)
        if body:
            _text_block(draw, body, (60, y+16, W-120), _font(28, False, theme), theme.muted, gap=8, max_lines=3)
    else:
        draw.rounded_rectangle((48, 150, W-48, 540), radius=30, fill=_mix(theme.bg1, theme.bg2, 0.5),
                               outline=_mix(theme.bg2, theme.text, 0.15), width=2)
        kind = str(scene.get("visual_type", "abstract")).lower()
        _draw_visual(draw, kind if kind in VISUALS else "abstract", W//2, 342, accent, _mix(theme.text, accent, 0.1))
        y = _text_block(draw, title, (58, 590, W-116), _font(47, True, theme), theme.text, gap=8, max_lines=3)
        if body:
            _text_block(draw, body, (60, y+18, W-120), _font(27, False, theme), theme.muted, gap=8, max_lines=4)
    draw.text((56, H-80), f"{index+1:02d}  /  {count:02d}", font=_font(19, True, theme), fill=theme.muted)
    image.save(path, quality=94)


def render(scenes: list[dict[str, Any]], duration: float, output: Path, theme: Theme | None = None):
    """Dựng video câm ``output`` dài ``duration`` giây; mỗi cảnh một khung + zoom chậm (Ken Burns)."""
    theme = theme or Theme()
    if shutil.which("ffmpeg") is None:
        raise RuntimeError("Không tìm thấy FFmpeg để dựng video.")
    if not scenes:
        raise ValueError("Gói kịch bản chưa có phân cảnh.")
    output.parent.mkdir(parents=True, exist_ok=True)
    frames = Path(tempfile.mkdtemp(prefix="omnicast_frames_", dir=output.parent))
    weights = [max(1.0, float(s.get("end", 0)) - float(s.get("start", 0))) for s in scenes]
    total = sum(weights)
    durations = [max(1.0, duration * w / total) for w in weights]
    # Điều chỉnh sai số làm tròn để tổng thời lượng luôn khớp video dự kiến.
    durations[-1] = max(1.0, durations[-1] + duration - sum(durations))
    inputs, filters = [], []
    for i, scene in enumerate(scenes):
        image = frames / f"scene_{i:03}.png"
        _render_card(scene, i, len(scenes), image, theme)
        inputs += ["-loop", "1", "-framerate", str(FPS), "-t", f"{durations[i]:.3f}", "-i", str(image)]
        filters.append(f"[{i}:v]zoompan=z='min(zoom+0.00035,1.08)':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=1:s={W}x{H}:fps={FPS},"
                       f"trim=duration={durations[i]:.3f},setpts=PTS-STARTPTS,setsar=1,format=yuv420p[v{i}]")
    concat = "".join(f"[v{i}]" for i in range(len(scenes)))
    filters.append(f"{concat}concat=n={len(scenes)}:v=1:a=0[vout]")
    cmd = ["ffmpeg", "-y", "-loglevel", "error", *inputs, "-filter_complex", ";".join(filters),
           "-map", "[vout]", "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "22",
           "-pix_fmt", "yuv420p", "-t", f"{duration:.3f}", "-movflags", "+faststart", str(output)]
    try:
        subprocess.run(cmd, check=True, capture_output=True, text=True, timeout=max(180, duration * 8),
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except subprocess.CalledProcessError as exc:
        raise RuntimeError("FFmpeg không dựng được video: " + (exc.stderr or "lỗi không rõ")) from exc
    finally:
        shutil.rmtree(frames, ignore_errors=True)


def thumbnail(title: str, out: Path, theme: Theme | None = None, size: tuple[int, int] = (720, 1280),
              image: Path | None = None, kicker: str = "") -> Path:
    """Ảnh bìa: tiêu đề lớn trên nền màu thương hiệu (hoặc ảnh), logo góc. Dọc 720×1280 hoặc ngang 1280×720."""
    theme = theme or Theme()
    w, h = size
    base = _cover_fit(image, size) if image else None
    if base:
        base = Image.blend(base.filter(ImageFilter.GaussianBlur(2)), Image.new("RGB", size, theme.bg1), 0.45)
    else:
        base = _gradient(size, theme.bg1, theme.bg2)
    d = ImageDraw.Draw(base)
    d.ellipse((w - w // 3, -h // 6, w + w // 5, h // 4), fill=_mix(theme.bg2, theme.accent, 0.25))
    pad = w // 14
    landscape = w > h
    d.rectangle((pad, pad, pad + w // 8, pad + 10), fill=theme.accent)
    d.text((pad, pad + 28), (kicker or theme.label)[:40], font=_font(max(18, w // 30), True, theme), fill=theme.accent)
    size_px = (w // 11) if landscape else (w // 9)
    title = re.sub(r"\s+", " ", str(title or "")).strip()
    while True:
        font = _font(size_px, True, theme)
        lines = _wrap(d, title, font, w - 2 * pad - (w // 5 if landscape else 0))
        if len(lines) <= (3 if landscape else 5) or size_px <= 28:
            break
        size_px -= 4
    y = h // 3 if not landscape else h // 4
    for line in lines[: (3 if landscape else 5)]:
        d.text((pad + 3, y + 3), line, font=font, fill=(0, 0, 0))
        d.text((pad, y), line, font=font, fill=theme.text)
        y += int(size_px * 1.18)
    _paste_logo(base, theme.logo, w // 7, (w - pad - w // 7, h - pad - w // 7))
    out.parent.mkdir(parents=True, exist_ok=True)
    base.save(out, quality=92)
    return out
