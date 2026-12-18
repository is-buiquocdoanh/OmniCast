# Chép từ ClipForge `studio/media/skill_style.py` commit 545be41: chỉ đổi import; lịch sử chủ đề + cài đặt chung → `content/skill_ctx.py`.
"""Làm video skill (robotics-tiktok-video) PHONG PHÚ hơn mà không sửa skill của người dùng.

- THEMES: bảng màu + kiểu nền, áp vào render.py lúc chạy (skill_runner gọi ``apply_theme``). Engine 3D được exec vào
  globals của render.py nên dùng chung bảng màu ``C`` → khung 3D đổi màu theo.
- FORMATS: các cách kể chuyện/viral; tool chọn sẵn vài format + theme CHƯA dùng gần đây, AI chọn cái hợp chủ đề.
- Cover: ảnh bìa 1 giây đầu video (tiêu đề to, chữ nhấn màu, con số nổi bật) dựng bằng Pillow, ghép trước video.
"""
from __future__ import annotations

import json
import math
import random
import re
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

# ═════════════════════════ theme ═════════════════════════
THEMES: dict[str, dict] = {
    "neon": {"name": "Neon công nghệ (mặc định của skill)", "style": "grid", "accents": ["#22E5FF", "#2EE59D"],
             "hợp": "điện tử, cảm biến, AI, phần mềm", "palette": {}},
    "blueprint": {"name": "Bản vẽ kỹ thuật", "style": "blueprint", "accents": ["#FFD60A", "#5CE1E6", "#FFFFFF"],
                  "hợp": "cơ khí, kết cấu, động học, thiết kế, đo đạc",
                  "palette": dict(bg1=(6, 26, 54), bg2=(12, 46, 90), grid=(36, 84, 140), card=(10, 38, 74),
                                  card2=(14, 50, 96), border=(70, 128, 196), muted=(160, 190, 225),
                                  accent2=(92, 225, 230), code_bg=(6, 22, 44))},
    "carbon": {"name": "Công nghiệp carbon", "style": "diagonal", "accents": ["#FF7A1A", "#FFD60A", "#FF4D4D"],
               "hợp": "motor, pin, tải nặng, an toàn, sự cố, nhà máy",
               "palette": dict(bg1=(9, 9, 11), bg2=(26, 23, 22), grid=(44, 38, 34), card=(24, 21, 20),
                               card2=(34, 29, 27), border=(78, 64, 56), muted=(175, 163, 152),
                               accent2=(255, 122, 26), code_bg=(14, 12, 12))},
    "aurora": {"name": "Cực quang tím", "style": "aurora", "accents": ["#B388FF", "#00E5A0", "#FF6EC7"],
               "hợp": "AI, học máy, tương lai, so sánh công nghệ",
               "palette": dict(bg1=(12, 6, 30), bg2=(30, 12, 62), grid=(42, 26, 78), card=(26, 16, 54),
                               card2=(36, 22, 72), border=(84, 62, 146), muted=(182, 168, 216),
                               accent2=(120, 92, 255), code_bg=(14, 8, 30))},
    "terminal": {"name": "Màn hình terminal", "style": "scan", "accents": ["#39FF88", "#00E5FF"],
                 "hợp": "ROS 2, lập trình, Linux, mạng, debug",
                 "palette": dict(bg1=(2, 10, 6), bg2=(4, 24, 14), grid=(10, 44, 26), card=(6, 24, 14),
                                 card2=(10, 34, 20), border=(26, 96, 54), muted=(132, 192, 152),
                                 text=(224, 255, 232), accent2=(0, 200, 120), code_bg=(2, 12, 6))},
    "sunset": {"name": "Hoàng hôn ấm", "style": "dots", "accents": ["#FF9F43", "#FF5C8A", "#FFD60A"],
               "hợp": "câu chuyện, con người + robot, nghề nghiệp, sai lầm thường gặp",
               "palette": dict(bg1=(22, 8, 16), bg2=(58, 18, 34), grid=(84, 32, 50), card=(42, 16, 28),
                               card2=(56, 22, 38), border=(112, 52, 72), muted=(222, 172, 182),
                               accent2=(255, 140, 80), code_bg=(20, 8, 14))},
    "slate": {"name": "Tối giản xám", "style": "minimal", "accents": ["#4DA3FF", "#FFFFFF", "#00D1B2"],
              "hợp": "khái niệm nền, định nghĩa, so sánh số liệu sạch sẽ",
              "palette": dict(bg1=(13, 16, 21), bg2=(24, 29, 37), grid=(34, 40, 50), card=(26, 31, 40),
                              card2=(32, 38, 49), border=(60, 68, 82), muted=(152, 162, 177), code_bg=(12, 15, 20))},
}


def _themed_background(mod, theme: dict):
    """Lớp Background thay thế (cùng giao diện: __init__(acc, seed), frame(t) → ảnh RGBA W×H)."""
    W, H, C = mod.W, mod.H, mod.C
    style = theme["style"]

    class Background:
        def __init__(self, acc, seed=3):
            self.acc, self.rnd = acc, random.Random(seed)
            t = np.linspace(0, 1, H)[:, None, None]
            k = np.clip(1 - np.abs(t - 0.45) * 1.6, 0, 1)
            arr = np.array(C["bg1"], float) + (np.array(C["bg2"], float) - np.array(C["bg1"], float)) * k
            img = Image.fromarray(np.broadcast_to(arr, (H, W, 3)).astype("uint8"))
            img = self._pattern(img)
            glow = Image.new("RGB", (W, H), (0, 0, 0))
            gd = ImageDraw.Draw(glow)
            g1 = {"carbon": 0.30, "minimal": 0.16, "aurora": 0.42}.get(style, 0.32)
            gd.ellipse([620, -260, 1340, 460], fill=tuple(int(c * g1) for c in acc))
            gd.ellipse([-380, 1100, 300, 1780], fill=tuple(int(c * 0.18) for c in C["accent2"]))
            if style == "aurora":
                gd.ellipse([-300, 300, 700, 1100], fill=tuple(int(c * 0.30) for c in C["accent2"]))
            glow = glow.filter(ImageFilter.GaussianBlur(170))
            base = np.clip(np.asarray(img, "int16") + np.asarray(glow, "int16"), 0, 255).astype("float32")
            shade = np.ones(H, "float32")
            ys = np.arange(H)
            shade[ys >= 1330] = 1 - np.minimum(0.6, (ys[ys >= 1330] - 1330) * 0.0018)
            if style == "minimal":               # vignette nhẹ
                xs = np.abs(np.linspace(-1, 1, W))[None, :] ** 2
                base *= (1 - 0.25 * xs)[:, :, None]
            self.base = (base * shade[:, None, None]).astype("uint8")
            if style == "aurora":                # nền cao hơn khung → trượt lên xuống chậm (không giật vòng lặp)
                self.tall = np.concatenate([self.base, self.base[::-1][:160]], axis=0)
            self.line = (np.array(C["grid"], "float32")[None, :] * shade[:, None]).astype("uint8")
            n = {"minimal": 14, "scan": 40, "diagonal": 34, "dots": 26, "blueprint": 22}.get(style, 46)
            r = self.rnd
            self.parts = [(r.uniform(0, W), r.uniform(0, H), r.uniform(14, 46), r.uniform(1.5, 4), r.uniform(0, 6.28),
                           r.uniform(0.15, 0.55)) for _ in range(n)]

        def _pattern(self, img):
            """Hoạ tiết TĨNH nướng sẵn vào nền (chi phí 1 lần) — chuyển động lấy từ hạt + đường quét rẻ."""
            d = ImageDraw.Draw(img, "RGBA")
            g = (*C["grid"], 255)
            if style == "blueprint":
                for x in range(0, W, 30):
                    d.line([(x, 0), (x, H)], fill=(*C["grid"], 70), width=1)
                for y in range(0, H, 30):
                    d.line([(0, y), (W, y)], fill=(*C["grid"], 70), width=1)
                for x in range(0, W, 150):
                    d.line([(x, 0), (x, H)], fill=g, width=2)
            elif style == "diagonal":
                for x in range(-H, W, 56):
                    d.line([(x, H), (x + H, 0)], fill=(*C["grid"], 90), width=14)
            elif style == "scan":
                for y in range(0, H, 4):
                    d.line([(0, y), (W, y)], fill=(0, 0, 0, 60), width=1)
            elif style == "dots":
                for y in range(20, H, 48):
                    for x in range(20, W, 48):
                        d.ellipse([x - 2, y - 2, x + 2, y + 2], fill=(*C["grid"], 200))
            return img

        def frame(self, t):
            if style == "aurora":
                off = int(80 + 80 * math.sin(t * 0.25))
                a = self.tall[off:off + H].copy()
            else:
                a = self.base.copy()
            if style == "grid":                                    # giống skill gốc
                off = int(t * 24) % 60
                a[off::60, :, :] = self.line[off::60, None, :]
                a[:, 0::60, :] = self.line[:, None, :]
            elif style == "blueprint":                             # đường lớn ngang trôi lên
                off = int(t * 18) % 150
                a[off::150, :, :] = self.line[off::150, None, :]
            elif style == "scan":                                  # dải quét sáng chạy xuống
                y0 = int((t * 260) % (H + 200)) - 200
                lo, hi = max(0, y0), min(H, y0 + 140)
                if hi > lo:
                    a[lo:hi] = np.minimum(255, a[lo:hi].astype("uint16") + 14).astype("uint8")
            # vẽ lên ảnh RGB với bút RGBA thì Pillow mới pha trong suốt (vẽ thẳng lên RGBA là ghi đè, hạt to bị đặc)
            img = Image.fromarray(a)
            d = ImageDraw.Draw(img, "RGBA")
            acc = self.acc
            for x0, y0, v, r, ph, al in self.parts:
                tw = 0.6 + 0.4 * math.sin(t * 2 + ph)
                if style == "scan":                                # mưa ký tự: vệt rơi xuống
                    y = (y0 + t * v * 6) % H
                    d.line([(x0, y - 26), (x0, y)], fill=rgba(acc, 120 * al * tw), width=2)
                elif style == "diagonal":                          # tia lửa bay chéo lên
                    y = (y0 - t * v * 2.2) % H
                    x = (x0 + t * v * 1.1) % W
                    d.line([(x, y), (x - 6, y + 10)], fill=rgba(acc, 255 * al * tw), width=3)
                elif style == "dots":                              # bokeh to, mờ
                    y = (y0 - t * v * 0.6) % H
                    rr = r * 6
                    d.ellipse([x0 - rr, y - rr, x0 + rr, y + rr], fill=rgba(acc, 50 * al * tw))
                elif style == "blueprint":                         # dấu thập kỹ thuật
                    y = (y0 - t * v * 0.5) % H
                    d.line([(x0 - 9, y), (x0 + 9, y)], fill=rgba(acc, 200 * al * tw), width=2)
                    d.line([(x0, y - 9), (x0, y + 9)], fill=rgba(acc, 200 * al * tw), width=2)
                else:
                    y = (y0 - t * v * (0.5 if style == "minimal" else 1)) % H
                    x = x0 + math.sin(t * 0.8 + ph) * 18
                    d.ellipse([x - r, y - r, x + r, y + r], fill=rgba(acc, 255 * al * tw))
            return img.convert("RGBA")

    np, rgba = mod.np, mod.rgba
    return Background


def themes_enabled() -> bool:
    """Theme màu thay giao diện gốc của skill — người dùng muốn giữ giao diện cũ nên mặc định TẮT."""
    try:
        from omnicast.content import skill_ctx as settings
        return bool(settings.load().get("video", {}).get("skill_themes", False))
    except Exception:   # noqa: BLE001
        return False


NEON_ACCENT = "#22E5FF"     # màu nhấn gốc của skill (example-video.json)


def keep_original_look(video: dict, enabled: bool | None = None) -> bool:
    """Theme tắt → giữ nguyên giao diện Neon gốc: bỏ ``theme``, ép ``accent`` về cyan gốc. True nếu có sửa."""
    if themes_enabled() if enabled is None else enabled:
        return False
    changed = "theme" in video or str(video.get("accent", "")).upper() != NEON_ACCENT
    video.pop("theme", None)
    video["accent"] = NEON_ACCENT
    return changed


def apply_theme(mod, video: dict, enabled: bool | None = None) -> str:
    """Áp theme của video.json vào module render.py đã nạp (chỉ khi bật theme). Trả về tên theme đã dùng."""
    if not (themes_enabled() if enabled is None else enabled):
        return "neon"
    name = str(video.get("theme") or "neon")
    theme = THEMES.get(name)
    if not theme or name == "neon" or not hasattr(mod, "C") or not hasattr(mod, "Background"):
        return "neon"
    mod.C.update(theme["palette"])
    mod.Background = _themed_background(mod, theme)
    # Khung 3D / bảng số liệu của engine3d tô màu navy viết cứng → đổi sang nền tối của theme
    bg1 = theme["palette"].get("bg1", (4, 10, 22))
    panel = tuple(max(0, int(c * 0.75)) for c in bg1)
    remap = {(5, 14, 28): panel, (4, 12, 24): panel}
    orig = mod.rrect

    def rrect(d, box, r, fill=None, outline=None, width=2):
        if fill is not None and tuple(fill[:3]) in remap:
            fill = (*remap[tuple(fill[:3])], *fill[3:])
        return orig(d, box, r, fill=fill, outline=outline, width=width)

    mod.rrect = rrect
    return name


# ═════════════════════════ format (cách kể) ═════════════════════════
FORMATS: dict[str, dict] = {
    "lat_tay": {"name": "Lật tẩy hiểu lầm", "hook": "nêu niềm tin sai phổ biến rồi phủ định (\"Bạn nghĩ…? Sai.\")",
                "flow": "hook → gotcha/compare (tưởng vs thật) sớm → 3d giải thích → stat → outro hỏi người xem"},
    "doi_dau": {"name": "Đối đầu A vs B", "hook": "\"A hay B?\" + hứa câu trả lời bất ngờ",
                "flow": "hook → compare ngay cảnh 2 → 3d cho từng bên → stat bars → bullets kết luận → outro bình chọn"},
    "su_co": {"name": "Kể chuyện sự cố", "hook": "mở giữa tình huống (\"3 giờ sáng, robot đứng im giữa kho…\")",
              "flow": "hook → flow (diễn biến) → 3d nguyên nhân → gotcha → code/bullets cách sửa → outro"},
    "con_so": {"name": "Con số gây sốc", "hook": "một con số lớn bất ngờ trong tiêu đề",
               "flow": "hook → stat ngay cảnh 2 → 3d vì sao → compare → bullets → outro"},
    "giai_phau": {"name": "Giải phẫu bên trong", "hook": "câu hỏi \"bên trong X làm gì trong 1 giây?\"",
                  "flow": "hook → 2–3 cảnh 3d nối tiếp như từng bước → flow → term → outro (ít chữ, nhiều hình)"},
    "top_n": {"name": "Top N / checklist", "hook": "\"N lỗi/điều mà…\" (N = 3–5)",
              "flow": "hook → mỗi mục 1 cảnh (bullets/stat/code/3d xen kẽ) → mục tệ nhất để cuối dạng gotcha → outro"},
    "do_vui": {"name": "Đố vui / thử thách", "hook": "câu đố + \"dừng video lại đoán trước\"",
               "flow": "hook → term/compare gợi ý → stat hoặc 3d tiết lộ đáp án → giải thích → outro hỏi ai đoán đúng"},
    "truoc_sau": {"name": "Trước / sau khi sửa", "hook": "kết quả \"sau\" ấn tượng trước, rồi quay lại \"trước\"",
                  "flow": "hook → compare trước/sau → 3d chỗ sửa → stat cải thiện → code → outro"},
}


def recent_styles(projects: Path, limit: int = 8) -> list[dict]:
    """Phong cách các video skill gần nhất (để AI tránh lặp)."""
    out = []
    dirs = sorted((d for d in projects.glob("skill_*") if (d / "video.json").is_file()),
                  key=lambda d: d.stat().st_mtime, reverse=True)[:limit]
    for d in dirs:
        try:
            v = json.loads((d / "video.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        out.append({"title": v.get("title", ""), "format": v.get("format", "?"), "theme": v.get("theme", "neon"),
                    "accent": v.get("accent", ""), "scenes": [s.get("type", "?") for s in v.get("scenes", [])]})
    return out


def pick_options(recent: list[dict], seed: int | None = None, n: int = 3) -> tuple[list[str], list[str]]:
    """Chọn sẵn n format + n theme chưa dùng ở 3 video gần nhất (ngẫu nhiên để đa dạng)."""
    rnd = random.Random(seed)
    used_f = {r["format"] for r in recent[:3]}
    used_t = {r["theme"] for r in recent[:3]}
    fmts = [f for f in FORMATS if f not in used_f] or list(FORMATS)
    ths = [t for t in THEMES if t not in used_t] or list(THEMES)
    rnd.shuffle(fmts)
    rnd.shuffle(ths)
    return fmts[:n], ths[:n]


def brief(projects: Path, seed: int | None = None, themes: bool | None = None) -> str:
    """Khối hướng dẫn sáng tạo nối vào prompt: chọn format (+ theme nếu bật)/accent, không lặp video trước, viết cover."""
    themes = themes_enabled() if themes is None else themes
    recent = recent_styles(projects)
    fmts, ths = pick_options(recent, seed)
    lines = ["", "ĐA DẠNG & VIRAL (hệ thống yêu cầu — ưu tiên hơn cấu trúc cố định trong skill):",
             "Các video gần đây trông quá giống nhau. Video này PHẢI khác về cách kể, mô hình minh hoạ và trình tự cảnh.",
             "1) Chọn 1 FORMAT hợp chủ đề nhất trong các lựa chọn sau, ghi vào khoá `\"format\"`:"]
    lines += [f"   - {k}: {FORMATS[k]['name']} — hook: {FORMATS[k]['hook']}; trình tự: {FORMATS[k]['flow']}" for k in fmts]
    if themes:
        lines.append("2) Chọn 1 THEME hợp chủ đề, ghi vào khoá `\"theme\"`, và `accent` lấy 1 màu gợi ý của theme đó:")
        lines += [f"   - {k}: {THEMES[k]['name']} (hợp: {THEMES[k]['hợp']}; accent: {', '.join(THEMES[k]['accents'])})"
                  for k in ths]
    else:
        lines.append(f"2) Giữ NGUYÊN giao diện Neon gốc của skill: KHÔNG ghi khoá `theme`, `accent` luôn là \"{NEON_ACCENT}\".")
    lines += ["3) Trình tự cảnh theo format đã chọn (7–11 cảnh, vẫn mở bằng `hook` và kết bằng `outro`); KHÔNG lặp lại "
              "y nguyên trình tự loại cảnh của các video dưới đây; không phải video nào cũng cần `code`/`gotcha`.",
              "4) Hook viral: 1,5 giây đầu phải gây tò mò/bất ngờ; tiêu đề hook ≤ 9 từ, có từ nhấn *…*.",
              "5) Khoá `\"cover\"` cho ảnh bìa 1 giây đầu: {\"title\": \"≤ 7 từ, giật mạnh nhưng đúng sự thật, 1–2 từ "
              "nhấn bọc *…*\", \"kicker\": \"nhãn ngắn ≤ 3 từ, vd LỖI KINH ĐIỂN\", \"badge\": \"con số/ký hiệu ngắn ≤ 6 ký tự "
              "hoặc rỗng, vd 3.4×\", \"sub\": \"1 dòng phụ ≤ 8 từ\"}. Cover phải khác tiêu đề hook (đừng chép y nguyên)."]
    if recent:
        lines.append("Video gần đây (TRÁNH lặp format/trình tự):")
        lines += [f"   - {r['title'][:60]} | format={r['format']} | " + (f"theme={r['theme']} | " if themes else "")
                  + " → ".join(r["scenes"]) for r in recent[:6]]
    return "\n".join(lines)


# ═════════════════════════ cover 1 giây đầu ═════════════════════════
CW, CH = 1080, 1920
SAFE_L, SAFE_R = 80, 960                      # chừa cột nút TikTok bên phải
BADGE_MAX_Y = 1230                  # huy hiệu (cao ≈ 250) phải nằm trên vùng caption của TikTok


def _font(fonts: Path | None, name: str, size: int):
    for p in ([fonts / name] if fonts else []) + [Path("C:/Windows/Fonts/arialbd.ttf"),
                                                    Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")]:
        if p.is_file():
            return ImageFont.truetype(str(p), size)
    return ImageFont.load_default(size)


def _tokens(text: str) -> list[tuple[str, bool]]:
    """'Robot *đi lệch* rồi' → [(Robot,F),(đi,T),(lệch,T),(rồi,F)]."""
    out, hl = [], False
    for part in re.split(r"(\*)", text):
        if part == "*":
            hl = not hl
            continue
        for w in part.split():
            if out and not any(ch.isalnum() for ch in w):    # dấu câu đứng riêng → dính vào chữ trước
                out[-1] = (out[-1][0] + w, out[-1][1])
            else:
                out.append((w, hl))
    return out


def _wrap(tokens, font, maxw):
    lines, cur = [], []
    for w, h in tokens:
        test = " ".join(x for x, _ in cur + [(w, h)])
        if cur and font.getlength(test) > maxw:
            lines.append(cur)
            cur = []
        cur.append((w, h))
    if cur:
        lines.append(cur)
    return lines


def _hex(c: str) -> tuple[int, int, int]:
    c = (c or "#22E5FF").lstrip("#")
    try:
        return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))
    except ValueError:
        return (34, 229, 255)


def cover_spec(video: dict) -> dict:
    """Nội dung cover: AI viết trong video['cover']; thiếu thì suy từ tiêu đề + cảnh stat đầu tiên."""
    c = dict(video.get("cover") or {})
    meta = video.get("meta") or {}
    if not c.get("title"):
        # Video bài học: tiêu đề YouTube rất dài ("… | ROS 2 & Nav2 7.4") → dùng tên bài, phần sau "|" bỏ đi
        full = str(video.get("title", "")).split("|")[0].strip()
        title = str(meta.get("lesson") or full)
        if "*" not in title and ":" in title:                  # "Lớp an toàn: collision_monitor" → nhấn vế sau
            head, tail = title.split(":", 1)
            title = f"{head.strip()}: *{tail.strip()}*" if tail.strip() else head
        c["title"] = title
        if meta.get("lesson") and not c.get("sub") and ":" in full:
            c["sub"] = full.split(":", 1)[1].strip()
    if "badge" not in c and meta.get("episode"):
        c["badge"] = f"BÀI {meta['episode']}"[:8]
    if "badge" not in c:
        stat = next((s for s in video.get("scenes", []) if s.get("type") == "stat" and s.get("value")), None)
        c["badge"] = str(stat["value"]) if stat else ""
    if not c.get("kicker"):
        c["kicker"] = str(meta.get("series") or "ROBOTICS")
    return c


def make_cover(video: dict, backdrop: Path | None, fonts: Path | None, out: Path) -> Path:
    """Vẽ ảnh bìa 1080×1920: nền = khung hình 3D làm mờ + phủ tối, tiêu đề cực to có chữ nhấn màu, huy hiệu số."""
    spec = cover_spec(video)
    acc = _hex(video.get("accent"))
    theme = THEMES.get(str(video.get("theme") or "neon") if themes_enabled() else "neon", THEMES["neon"])
    bg1 = theme["palette"].get("bg1", (4, 10, 22))
    img = Image.new("RGB", (CW, CH), bg1)
    if backdrop and backdrop.is_file():
        # Chỉ lấy vùng khung 3D giữa khung hình (bỏ tiêu đề cảnh ở trên và phụ đề ở dưới), phóng to làm nền
        src = Image.open(backdrop).convert("RGB").resize((CW, CH))
        part = src.crop((40, 340, 1040, 1180))
        part = part.resize((1400, int(1400 * part.height / part.width))).filter(ImageFilter.GaussianBlur(13))  # nhãn chữ trong cảnh không đọc được
        mask = Image.new("L", part.size, 255)               # mép trên/dưới mờ dần, không lộ đường cắt
        md = ImageDraw.Draw(mask)
        fade = 260
        for i in range(fade):
            v = int(255 * (i / fade) ** 1.5)
            md.line([(0, i), (part.width, i)], fill=v)
            md.line([(0, part.height - 1 - i), (part.width, part.height - 1 - i)], fill=v)
        img.paste(part, ((CW - part.width) // 2, 520), mask)
        img = img.filter(ImageFilter.GaussianBlur(3))
    else:                                                   # không có khung 3D: hoạ tiết theo màu nhấn
        deco = Image.new("RGBA", (CW, CH))
        dd = ImageDraw.Draw(deco)
        cx, cy = 780, 1060
        for i, r in enumerate(range(120, 900, 95)):
            dd.ellipse([cx - r, cy - r, cx + r, cy + r], outline=(*acc, max(18, 90 - i * 10)), width=4)
        for y in range(40, CH, 60):
            for x in range(40, CW, 60):
                dd.ellipse([x - 2, y - 2, x + 2, y + 2], fill=(255, 255, 255, 28))
        img = Image.alpha_composite(img.convert("RGBA"), deco).convert("RGB")
    img = img.convert("RGBA")
    # phủ tối theo chiều dọc: giữa sáng hơn cho mô hình, trên/dưới tối để chữ nổi
    shade = Image.new("RGBA", (CW, CH))
    sd = ImageDraw.Draw(shade)
    for y in range(CH):
        k = abs(y - CH * 0.62) / (CH * 0.62)
        sd.line([(0, y), (CW, y)], fill=(*bg1, int(120 + 110 * min(1.0, k))))
    img.alpha_composite(shade)
    glow = Image.new("RGBA", (CW, CH))
    ImageDraw.Draw(glow).ellipse([-200, 380, 900, 1300], fill=(*acc, 70))
    img.alpha_composite(glow.filter(ImageFilter.GaussianBlur(160)))
    d = ImageDraw.Draw(img)

    y = 330
    kicker = str(spec.get("kicker") or "").upper()[:28]
    if kicker:                                              # nhãn nhỏ có nền màu nhấn
        f = _font(fonts, "Inter-ExtraBold.otf", 44)
        w = f.getlength(kicker)
        d.rounded_rectangle([SAFE_L, y, SAFE_L + w + 56, y + 78], 39, fill=acc)
        d.text((SAFE_L + 28, y + 12), kicker, font=f, fill=(10, 14, 20))
        y += 128

    title = str(spec.get("title") or "")
    toks = _tokens(title)
    sub = str(spec.get("sub") or "")
    f2 = _font(fonts, "Inter-SemiBold.otf", 54)
    sub_lines = _wrap([(w, False) for w in sub.split()], f2, SAFE_R - SAFE_L)[:2] if sub else []
    badge = str(spec.get("badge") or "").strip()[:8]
    # Tiêu đề to nhất mà vẫn ≤ 4 dòng và (nếu có huy hiệu) chừa chỗ cho huy hiệu dưới dòng phụ, trên vùng chữ TikTok
    limit = BADGE_MAX_Y if badge else CH
    size = 168
    while True:
        f = _font(fonts, "Inter-ExtraBold.otf", size)
        lines = _wrap(toks, f, SAFE_R - SAFE_L)
        end = y + len(lines) * int(size * 1.08) + 80 + 68 * len(sub_lines)
        if size <= 84 or (len(lines) <= 4 and end + 10 <= limit):
            break
        size -= 8
    lh = int(size * 1.08)
    for line in lines:
        x = SAFE_L
        for w, hl in line:
            col = acc if hl else (255, 255, 255)
            d.text((x + 6, y + 8), w, font=f, fill=(0, 0, 0, 160))                # bóng đổ
            d.text((x, y), w, font=f, fill=col, stroke_width=5, stroke_fill=(5, 8, 14))
            x += f.getlength(w + " ")
        y += lh
    y += 30
    rule_w = 220
    d.rounded_rectangle([SAFE_L, y, SAFE_L + rule_w, y + 12], 6, fill=acc)
    y += 50

    if sub_lines:
        for line in sub_lines:
            d.text((SAFE_L, y), " ".join(w for w, _ in line), font=f2, fill=(225, 232, 242),
                   stroke_width=3, stroke_fill=(5, 8, 14))
            y += 68

    if badge:                                               # "sticker" xoay nhẹ ở góc dưới phải
        fb = _font(fonts, "Inter-ExtraBold.otf", 120 if len(badge) <= 4 else 92)
        bw = int(fb.getlength(badge)) + 90
        st = Image.new("RGBA", (bw + 40, 220))
        sdd = ImageDraw.Draw(st)
        sdd.rounded_rectangle([20, 20, bw + 20, 200], 40, fill=acc, outline=(255, 255, 255), width=6)
        sdd.text((20 + 45, 42), badge, font=fb, fill=(10, 14, 20))
        st = st.rotate(-7, expand=True, resample=Image.BICUBIC)
        img.alpha_composite(st, (max(SAFE_L, SAFE_R - st.width + 30), max(y + 10, 1100)))   # luôn dưới dòng phụ, không đè chữ
    out.parent.mkdir(parents=True, exist_ok=True)
    img.convert("RGB").save(out, quality=95)
    return out


def scene_times(script_md: Path) -> list[tuple[float, float, str]]:
    """Đọc bảng thời gian cảnh trong script.md của render.py: | i | a–bs | type | … |."""
    out = []
    if script_md.is_file():
        for m in re.finditer(r"^\|\s*\d+\s*\|\s*([\d.]+)–([\d.]+)s\s*\|\s*(\w+)", script_md.read_text(encoding="utf-8"), re.M):
            out.append((float(m.group(1)), float(m.group(2)), m.group(3)))
    return out


def grab_frame(video: Path, t: float, out: Path) -> Path | None:
    r = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{t:.2f}", "-i", str(video), "-frames:v", "1",
                        str(out)], capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return out if r.returncode == 0 and out.is_file() else None


def backdrop_time(times: list[tuple[float, float, str]]) -> float | None:
    """Khung làm nền cover: giữa cảnh 3d đầu tiên (mô hình đang chạy). Không có cảnh 3d → None (nền theme),
    vì khung hook/các cảnh chữ làm cover lộ chữ mờ phía sau."""
    for a, b, kind in times:
        if kind == "3d":
            return a + (b - a) * 0.6
    return None


COVER_SECONDS = 1.0


def prepend_cover(video: Path, cover: Path, seconds: float = COVER_SECONDS) -> None:
    """Ghép ``seconds`` giây ảnh cover vào ĐẦU video (ghi đè). Tiếng của video lùi lại tương ứng."""
    ms = int(seconds * 1000)
    tmp = video.with_name(video.stem + ".cover_tmp" + video.suffix)
    graph = (f"[0:v]scale={CW}:{CH},fps=30,format=yuv420p,setsar=1[c];[1:v]fps=30,format=yuv420p,setsar=1[v];"
             f"[c][v]concat=n=2:v=1:a=0[vv];[1:a]adelay={ms}:all=1[a]")
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-framerate", "30", "-t", f"{seconds:.2f}",
           "-i", str(cover), "-i", str(video), "-filter_complex", graph, "-map", "[vv]", "-map", "[a]",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "aac", "-b:a", "160k",
           "-movflags", "+faststart", str(tmp)]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if r.returncode != 0 or not tmp.is_file():
        tmp.unlink(missing_ok=True)
        raise RuntimeError("ffmpeg ghép cover lỗi: " + r.stderr.strip()[-300:])
    tmp.replace(video)
