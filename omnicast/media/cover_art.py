# Chép từ ClipForge `studio/media/cover_art.py` commit 545be41: chỉ đổi import; lịch sử chủ đề + cài đặt chung → `content/skill_ctx.py`.
"""Ảnh bìa NHIỀU MÔ HÌNH: vẽ riêng các mô hình 3D của video (cover_runner) rồi ghép thành poster.

- Dọc 1080×1920 (video ngắn, ghép vào 1 giây đầu): 1 mô hình lớn ở giữa + 2 thẻ mô hình nhỏ (góc nhìn/mô hình khác),
  tiêu đề to phía trên, huy hiệu số.
- Ngang 1280×720 (video bài học → thumbnail YouTube): chữ bên trái, mô hình lớn bên phải + 1 thẻ nhỏ.

Video không có mô hình 3D nào vẽ được → trả None, nơi gọi dùng ảnh bìa chữ cũ (skill_style.make_cover).
"""
from __future__ import annotations

import json
import logging
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

from omnicast.media.skill_style import THEMES, _font, _hex, _tokens, _wrap, cover_spec, themes_enabled

log = logging.getLogger("omnicast.cover_art")

RUNNER = Path(__file__).with_name("cover_runner.py")
MODE_KEYS = ("mode", "mode3d")


# ═════════════════════════ chọn & vẽ mô hình ═════════════════════════
def pick_models(video: dict, times: list[tuple[float, float, str]], n: int = 3) -> list[dict]:
    """Chọn tối đa ``n`` khung mô hình: ưu tiên cảnh 3d, mỗi mô hình một lần; thiếu thì lấy cùng mô hình ở góc khác.
    ``tl`` = 60 % thời lượng cảnh — lúc mô hình đã hiện đủ nhãn."""
    found: list[dict] = []
    scenes = video.get("scenes") or []
    order = sorted(range(len(scenes)), key=lambda i: scenes[i].get("type") != "3d")   # cảnh 3d trước, giữ thứ tự
    for i in order:
        sc = scenes[i]
        mode = next((str(sc[k]) for k in MODE_KEYS if sc.get(k)), "")
        if not mode or any(f["mode"] == mode for f in found):
            continue
        a, b = (times[i][0], times[i][1]) if i < len(times) else (0.0, 10.0)
        sp = max(2.0, (b - a) * 0.9)
        found.append({"mode": mode, "sp": round(sp, 2), "tl": round(sp * 0.62, 2), "az": 0.0})
    if not found:
        return []
    angles = [0.75, -0.75, 1.4]
    k = 0
    while len(found) < n:                                   # ít mô hình: cùng mô hình nhìn từ góc khác
        base = found[k % len(found)]
        found.append(base | {"az": angles[k % len(angles)], "tl": round(base["sp"] * 0.85, 2)})
        k += 1
    return found[:n]


def render_models(render_py: Path, picks: list[dict], sizes: list[tuple[int, int]], accent: tuple, work: Path,
                  zooms: list[float] | None = None) -> list[Path | None]:
    """Gọi cover_runner (tiến trình riêng) vẽ từng mô hình ra PNG nền trong suốt. Lỗi → None ở vị trí đó."""
    work.mkdir(parents=True, exist_ok=True)
    jobs = []
    for i, (p, (w, h)) in enumerate(zip(picks, sizes, strict=False)):
        jobs.append(p | {"w": w, "h": h, "accent": list(accent), "zoom": (zooms or [1.0] * 9)[i],
                         "out": str(work / f"model_{i}.png")})
    for j in jobs:
        Path(j["out"]).unlink(missing_ok=True)
    jf = work / "cover_jobs.json"
    jf.write_text(json.dumps(jobs, ensure_ascii=False), encoding="utf-8")
    env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}
    r = subprocess.run([sys.executable, str(RUNNER), str(render_py), str(jf)], cwd=render_py.parent, env=env,
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if r.returncode != 0:
        log.warning("cover_runner lỗi: %s", (r.stderr or r.stdout).strip()[-400:])
    return [Path(j["out"]) if Path(j["out"]).is_file() else None for j in jobs]


def clip_frames(video: dict, project: Path, work: Path) -> list[Path]:
    """Khung giữa của các clip mô phỏng thật (video bài học) — dùng làm thẻ ảnh nhỏ."""
    from omnicast.media.skill_style import grab_frame
    out = []
    for i, sc in enumerate(s for s in video.get("scenes") or [] if s.get("type") == "clip" and s.get("clip")):
        src = Path(str(sc["clip"]))
        src = src if src.is_absolute() else project / src
        if src.is_file():
            f = grab_frame(src, 1.5, work / f"clip_{i}.png")
            if f:
                out.append(f)
    return out


# ═════════════════════════ vẽ ═════════════════════════
def _palette(video: dict) -> tuple[tuple, tuple]:
    theme = THEMES.get(str(video.get("theme") or "neon") if themes_enabled() else "neon", THEMES["neon"])
    pal = theme["palette"]
    return pal.get("bg1", (4, 10, 22)), pal.get("bg2", (10, 26, 48))


def _background(size: tuple[int, int], video: dict, acc: tuple, glow_at: tuple[int, int], glow_r: int) -> Image.Image:
    W, H = size
    bg1, bg2 = _palette(video)
    img = Image.new("RGBA", size)
    d = ImageDraw.Draw(img)
    for y in range(H):
        k = y / H
        d.line([(0, y), (W, y)], fill=tuple(int(bg1[c] + (bg2[c] - bg1[c]) * (1 - abs(k - 0.55) * 1.6)) for c in range(3)))
    glow = Image.new("RGBA", size)
    gd = ImageDraw.Draw(glow)
    gx, gy = glow_at
    gd.ellipse([gx - glow_r, gy - glow_r, gx + glow_r, gy + glow_r], fill=(*acc, 95))
    gd.ellipse([W - glow_r // 2, -glow_r // 3, W + glow_r // 2, glow_r // 2], fill=(*acc, 40))
    img.alpha_composite(glow.filter(ImageFilter.GaussianBlur(glow_r // 3)))
    dots = Image.new("RGBA", size)
    dd = ImageDraw.Draw(dots)
    step = max(40, W // 22)
    for y in range(step // 2, H, step):
        for x in range(step // 2, W, step):
            dd.ellipse([x - 2, y - 2, x + 2, y + 2], fill=(255, 255, 255, 22))
    img.alpha_composite(dots)
    return img


def _feather(im: Image.Image, soft: float = 0.38, cy: float = 0.52, grow: float = 1.0) -> Image.Image:
    """Mờ dần theo hình elip từ giữa ra mép: sàn lưới của mô hình tan vào nền, không lộ cạnh thẳng."""
    w, h = im.size
    yy, xx = np.mgrid[0:h, 0:w]
    r = np.sqrt(((xx - w / 2) / (w / 2 * grow)) ** 2 + ((yy - h * cy) / (h / 2)) ** 2)
    k = np.clip((1.0 - r) / soft, 0.0, 1.0)
    k = k * k * (3 - 2 * k)                                 # smoothstep: không có vệt chuyển
    m = Image.fromarray((k * 255).astype("uint8"), "L")
    im = im.copy()
    im.putalpha(ImageChops.multiply(im.getchannel("A"), m))
    return im


def _card(content: Image.Image, acc: tuple, angle: float, radius: int = 26, border: int = 5) -> Image.Image:
    """Thẻ ảnh: nền tối bo góc, viền màu nhấn, bóng đổ, xoay nhẹ."""
    w, h = content.size
    pad = 40
    card = Image.new("RGBA", (w + pad * 2, h + pad * 2))
    shadow = Image.new("RGBA", card.size)
    ImageDraw.Draw(shadow).rounded_rectangle([pad + 10, pad + 18, pad + w + 10, pad + h + 18], radius, fill=(0, 0, 0, 170))
    card.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(14)))
    body = Image.new("RGBA", (w, h), (6, 14, 28, 245))
    body.alpha_composite(content.convert("RGBA"))
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, w - 1, h - 1], radius, fill=255)
    card.paste(body, (pad, pad), mask)
    ImageDraw.Draw(card).rounded_rectangle([pad, pad, pad + w - 1, pad + h - 1], radius, outline=(*acc, 255), width=border)
    return card.rotate(angle, expand=True, resample=Image.BICUBIC)


def _fit_cover(im: Image.Image, w: int, h: int) -> Image.Image:
    """Cắt-phóng ảnh (khung clip) cho đầy khung w×h."""
    k = max(w / im.width, h / im.height)
    im = im.convert("RGBA").resize((int(im.width * k) + 1, int(im.height * k) + 1), Image.LANCZOS)
    x, y = (im.width - w) // 2, (im.height - h) // 2
    return im.crop((x, y, x + w, y + h))


def _title(d: ImageDraw.ImageDraw, toks, fonts, x: int, y: int, maxw: int, max_lines: int, size: int, min_size: int,
           bottom: int, acc: tuple) -> int:
    """Tiêu đề to nhất vừa ``max_lines`` dòng và kết thúc trước ``bottom``. Trả về y dưới khối chữ."""
    while True:
        f = _font(fonts, "Inter-ExtraBold.otf", size)
        lines = _wrap(toks, f, maxw)
        widest = max((f.getlength(" ".join(w for w, _ in ln)) for ln in lines), default=0)   # 1 từ dài (collision_monitor)
        if size <= min_size or (len(lines) <= max_lines and widest <= maxw
                                and y + len(lines) * int(size * 1.06) <= bottom):
            break
        size -= 6
    lh = int(size * 1.06)
    sw = max(3, size // 26)
    for line in lines:
        cx = x
        for w, hl in line:
            d.text((cx + sw + 2, y + sw + 4), w, font=f, fill=(0, 0, 0, 170))
            d.text((cx, y), w, font=f, fill=acc if hl else (255, 255, 255), stroke_width=sw, stroke_fill=(4, 8, 16))
            cx += f.getlength(w + " ")
        y += lh
    return y


def _kicker(d: ImageDraw.ImageDraw, text: str, fonts, x: int, y: int, size: int, acc: tuple) -> int:
    if not text:
        return y
    f = _font(fonts, "Inter-ExtraBold.otf", size)
    w = f.getlength(text)
    h = int(size * 1.75)
    d.rounded_rectangle([x, y, x + w + size * 1.3, y + h], h // 2, fill=acc)
    d.text((x + size * 0.65, y + (h - size) * 0.42), text, font=f, fill=(8, 12, 20))
    return y + h


def _sub(d: ImageDraw.ImageDraw, text: str, fonts, x: int, y: int, maxw: int, size: int, bottom: int) -> int:
    """Dòng phụ ≤ 2 dòng, chỉ vẽ phần còn vừa trước ``bottom``."""
    if not text:
        return y
    f = _font(fonts, "Inter-SemiBold.otf", size)
    for line in _wrap([(w, False) for w in text.split()], f, maxw)[:2]:
        if y + size * 1.25 > bottom:
            break
        d.text((x, y), " ".join(w for w, _ in line), font=f, fill=(222, 230, 242), stroke_width=3, stroke_fill=(4, 8, 16))
        y += int(size * 1.3)
    return y


def _badge(img: Image.Image, text: str, fonts, xy: tuple[int, int], size: int, acc: tuple, angle: float = -7) -> None:
    if not text:
        return
    fb = _font(fonts, "Inter-ExtraBold.otf", size)
    bw, bh = int(fb.getlength(text)) + size, int(size * 1.5)
    st = Image.new("RGBA", (bw + 40, bh + 40))
    sd = ImageDraw.Draw(st)
    sd.rounded_rectangle([20, 20, bw + 20, bh + 20], bh // 3, fill=acc, outline=(255, 255, 255), width=max(4, size // 20))
    sd.text((20 + size // 2, 20 + (bh - size) * 0.38), text, font=fb, fill=(8, 12, 20))
    st = st.rotate(angle, expand=True, resample=Image.BICUBIC)
    img.alpha_composite(st, (max(0, xy[0] - st.width), xy[1]))


def poster(video: dict, hero: Path, insets: list[Path], fonts: Path | None, out: Path) -> Path:
    """Ảnh bìa dọc 1080×1920. Nội dung quan trọng nằm trong vùng 3:4 giữa (y 240–1680) — lưới hồ sơ TikTok cắt ở đó."""
    W, H = 1080, 1920
    spec = cover_spec(video)
    acc = _hex(video.get("accent"))
    img = _background((W, H), video, acc, (540, 1060), 620)
    hero_im = Image.open(hero).convert("RGBA")
    img.alpha_composite(_feather(hero_im, 0.4, 0.55, 1.12), ((W - hero_im.width) // 2, 540))
    # thẻ nhỏ đè mép dưới mô hình lớn
    spots = [(48, 1270, -4.0), (W - 48, 1235, 4.0)]
    for p, (x, y, ang) in zip(insets[:2], spots, strict=False):
        c = _card(Image.open(p), acc, ang)
        img.alpha_composite(c, (x if x < W // 2 else x - c.width, y))
    # dải tối phía trên cho chữ
    shade = Image.new("RGBA", (W, H))
    sd = ImageDraw.Draw(shade)
    bg1, _ = _palette(video)
    for y in range(0, 760):
        sd.line([(0, y), (W, y)], fill=(*bg1, int(235 * (1 - (y / 760) ** 2.2))))
    img.alpha_composite(shade)
    d = ImageDraw.Draw(img)
    y = _kicker(d, str(spec.get("kicker") or "").upper()[:30], fonts, 70, 200, 40, acc) + 34
    y = _title(d, _tokens(str(spec.get("title") or "")), fonts, 70, y, W - 140, 3, 132, 80, 700, acc)
    _sub(d, str(spec.get("sub") or ""), fonts, 72, y + 6, W - 140, 46, 760)
    _badge(img, str(spec.get("badge") or "").strip()[:8], fonts, (W - 40, 1090), 92, acc)
    out.parent.mkdir(parents=True, exist_ok=True)
    img.convert("RGB").save(out, quality=95)
    return out


def thumbnail(video: dict, hero: Path, insets: list[Path], fonts: Path | None, out: Path) -> Path:
    """Thumbnail ngang 1280×720 (YouTube): chữ trái, mô hình lớn phải, 1 thẻ nhỏ. Góc dưới phải YouTube che bằng thời lượng."""
    W, H = 1280, 720
    spec = cover_spec(video)
    acc = _hex(video.get("accent"))
    img = _background((W, H), video, acc, (900, 380), 420)
    hero_im = Image.open(hero).convert("RGBA")
    img.alpha_composite(_feather(hero_im, 0.36, 0.5), (W - hero_im.width + 20, (H - hero_im.height) // 2 + 10))
    if insets:
        c = _card(Image.open(insets[0]), acc, 4.0, radius=16, border=4)
        img.alpha_composite(c, (560, H - c.height + 10))          # giữa-dưới: tránh góc phải dưới (YouTube ghi thời lượng)
    shade = Image.new("RGBA", (W, H))
    sd = ImageDraw.Draw(shade)
    bg1, _ = _palette(video)
    for x in range(0, 700):
        sd.line([(x, 0), (x, H)], fill=(*bg1, int(225 * (1 - (x / 700) ** 2.4))))
    img.alpha_composite(shade)
    d = ImageDraw.Draw(img)
    y = _kicker(d, str(spec.get("kicker") or "").upper()[:40], fonts, 52, 56, 26, acc) + 26
    y = _title(d, _tokens(str(spec.get("title") or "")), fonts, 52, y, 640, 4, 92, 52, 500, acc)
    y = _sub(d, str(spec.get("sub") or ""), fonts, 54, y + 4, 600, 30, 560)
    _badge(img, str(spec.get("badge") or "").strip()[:8], fonts, (330, min(y + 14, 560)), 62, acc, angle=-5)
    out.parent.mkdir(parents=True, exist_ok=True)
    img.convert("RGB").save(out, quality=92)
    return out


def build(render_py: Path, project: Path, video: dict, times: list[tuple[float, float, str]], fonts: Path | None,
          out: Path, landscape: bool = False) -> Path | None:
    """Vẽ mô hình rồi ghép ảnh bìa (dọc) hoặc thumbnail (ngang). Không có mô hình vẽ được → None."""
    picks = pick_models(video, times, 3)
    if not picks or not render_py.is_file():
        return None
    work = project / "cover_work"
    acc = _hex(video.get("accent"))
    if landscape:
        sizes, zooms = [(860, 700), (320, 210), (320, 210)], [1.0, 1.25, 1.25]
    else:
        sizes, zooms = [(1080, 900), (440, 330), (440, 330)], [1.12, 1.3, 1.3]
    imgs = render_models(render_py, picks, sizes, acc, work, zooms)
    hero = next((p for p in imgs if p), None)
    if hero is None:
        return None
    small = [p for p in imgs if p and p != hero]
    clips = clip_frames(video, project, work)                  # bài học: khung mô phỏng thật
    iw, ih = sizes[1]
    for i, c in enumerate(clips[:2]):                           # sau thẻ mô hình: mô hình bắt mắt hơn ảnh trang web
        f = work / f"clipfit_{i}.png"
        _fit_cover(Image.open(c), iw, ih).save(f)
        small.append(f)
    return (thumbnail if landscape else poster)(video, hero, small, fonts, out)
