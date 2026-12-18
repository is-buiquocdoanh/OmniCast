"""Ghép hồ sơ thương hiệu vào prompt — dùng chung cho MỌI engine (bài viết, ý tưởng, biến thể, video…).

Mỗi prompt bắt đầu bằng ``brand_context(brand)`` để AI viết đúng lĩnh vực, đối tượng, giọng văn của thương hiệu đó.
"""
from __future__ import annotations

from omnicast.ai import providers

MAX_SAMPLE = 2500          # mỗi bài mẫu tối đa (ký tự) — bài mẫu quá dài làm tốn token, AI chép nguyên văn
MAX_SAMPLES = 4
LANGUAGES = {"vi": "tiếng Việt", "en": "tiếng Anh"}


def _lines(value) -> list[str]:
    if isinstance(value, str):
        value = value.splitlines()
    return [str(v).strip() for v in (value or []) if str(v).strip()]


def brand_context(brand: dict) -> str:
    """Khối mô tả thương hiệu. Dòng ``Thương hiệu: …`` được AI giả lập (mock) đọc lại — giữ đúng định dạng."""
    p = brand.get("profile") or {}
    lang = LANGUAGES.get(brand.get("language") or "vi", brand.get("language") or "tiếng Việt")
    out = [f"Thương hiệu: {brand['name']}",
           f"Lĩnh vực: {brand.get('niche') or 'chưa ghi — suy ra từ tên và chủ đề'}",
           f"Ngôn ngữ viết: {lang}"]
    if p.get("audience"): out.append(f"Đối tượng: {p['audience']}")
    if p.get("tone"): out.append(f"Giọng văn: {p['tone']}")
    if topics := _lines(p.get("topics")): out.append("Chủ đề chính của kênh: " + "; ".join(topics[:30]))
    if p.get("cta"): out.append(f"Lời kêu gọi hành động ưa dùng: {p['cta']}")
    if banned := _lines(p.get("banned_words")):
        out.append("TỪ/CỤM TỪ CẤM (tuyệt đối không dùng): " + ", ".join(banned))
    if tags := hashtags(p.get("default_hashtags")): out.append("Hashtag thương hiệu (luôn kèm): " + " ".join(tags))
    out.append(style_block(p))
    return "\n".join(x for x in out if x)


def style_block(profile: dict) -> str:
    """Văn phong mẫu (chép ý từ ClipForge content/article.py): ghi chú + vài bài mẫu để AI bắt chước."""
    samples = [s[:MAX_SAMPLE] for s in _lines_blocks(profile.get("style_samples"))][:MAX_SAMPLES]
    notes = (profile.get("style_notes") or "").strip()
    if not samples and not notes:
        return ""
    out = "\nVĂN PHONG CẦN BẮT CHƯỚC (ưu tiên hơn quy tắc trình bày mặc định):"
    if notes:
        out += f"\n{notes}"
    for i, s in enumerate(samples, 1):
        out += f"\n--- Bài mẫu {i} ---\n{s}"
    if samples:
        out += ("\n--- Hết bài mẫu ---\nBắt chước giọng văn, độ dài, cách mở bài, xuống dòng, dùng emoji, cách kết và kiểu "
                "hashtag của bài mẫu. KHÔNG chép lại nội dung bài mẫu.")
    return out


def _lines_blocks(value) -> list[str]:
    """Bài mẫu: danh sách, hoặc một chuỗi các bài ngăn nhau bằng dòng ``---``."""
    if isinstance(value, str):
        value = [b for b in value.split("\n---\n")]
    return [str(v).strip() for v in (value or []) if str(v).strip()]


def hashtags(value) -> list[str]:
    """Chuẩn hoá hashtag: có '#', không khoảng trắng, bỏ trùng (không phân biệt hoa thường), giữ thứ tự."""
    if isinstance(value, str):
        value = value.replace(",", " ").split()
    out, seen = [], set()
    for tag in value or []:
        tag = "#" + "".join(str(tag).strip().lstrip("#").split())
        if len(tag) > 1 and tag.lower() not in seen:
            seen.add(tag.lower())
            out.append(tag)
    return out


def banned_found(brand: dict, *texts: str) -> list[str]:
    """Từ cấm xuất hiện trong văn bản (không phân biệt hoa thường) — để cảnh báo người duyệt."""
    joined = "\n".join(texts).lower()
    return [w for w in _lines((brand.get("profile") or {}).get("banned_words")) if w.lower() in joined]


def ai_choice(brand: dict, provider: str | None = None, model: str | None = None) -> providers.Choice:
    """AI dùng cho thương hiệu: chọn trong yêu cầu > AI riêng của thương hiệu > AI mặc định."""
    own = (brand.get("profile") or {}).get("ai") or {}
    if provider:
        return providers.resolve(provider, model or None)
    return providers.resolve(own.get("provider") or None, own.get("model") or None)
