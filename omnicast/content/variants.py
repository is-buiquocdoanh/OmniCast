"""Biến thể theo nền tảng: từ một nội dung gốc → caption / tiêu đề / hashtag riêng cho Facebook, YouTube, TikTok.

Hai cách: ``generate`` (AI viết lại cho hợp từng nền tảng) và ``basic`` (cắt ghép không cần AI — dùng khi hết hạn mức).
Dù cách nào, kết quả luôn qua ``fit`` để đúng giới hạn ký tự của nền tảng (docs/06-nen-tang-mang-xa-hoi.md).
"""
from __future__ import annotations

import re

from omnicast.ai import providers
from omnicast.brands import service as brands
from omnicast.channels import service as channels
from omnicast.content import prompts, store

PLATFORMS = ("facebook", "youtube", "tiktok")
CHANNEL_TO_PLATFORM = {"facebook_page": "facebook", "youtube_channel": "youtube", "tiktok_account": "tiktok"}
LIMITS = {   # ký tự; YouTube mô tả tính theo byte UTF-8
    "facebook": {"caption": 5000, "hashtags": 5},
    "youtube": {"title": 100, "description_bytes": 5000, "hashtags": 15},
    "tiktok": {"text": 2200, "hashtags": 6},
}

SYSTEM = ("Bạn là chuyên gia nội dung đa nền tảng. Bạn viết lại một nội dung gốc cho hợp từng mạng xã hội, giữ đúng thông tin, "
          "không bịa thêm. Chỉ trả JSON.")

GUIDE = {
    "facebook": '"facebook":{"caption":"bài đầy đủ, đoạn ngắn, kết bằng câu hỏi","hashtags":["#.."]}',
    "youtube": '"youtube":{"title":"≤ 70 ký tự, có từ khoá chính, không giật tít","description":"2–4 câu tóm tắt + lời kêu gọi đăng ký","hashtags":["#.."]}',
    "tiktok": '"tiktok":{"caption":"1–2 câu ngắn gây tò mò, có emoji","hashtags":["#.."]}',
}


def cut(text: str, limit: int) -> str:
    """Cắt ở ranh giới từ, thêm '…' nếu phải cắt."""
    text = text.strip()
    if len(text) <= limit:
        return text
    head = text[: limit - 1]
    if " " in head[limit // 2:]:
        head = head[: head.rfind(" ")]
    return head.rstrip(" ,.;:-") + "…"


def cut_bytes(text: str, limit: int) -> str:
    text = text.strip()
    if limit < 8:
        return ""
    while len(text.encode("utf-8")) > limit:
        text = cut(text, max(1, len(text) - max(20, (len(text.encode("utf-8")) - limit) // 2)))
    return text


def first_line_title(text: str, limit: int = 100) -> str:
    """Dòng đầu, bỏ link + hashtag (chép ý ``meta_title`` của ClipForge)."""
    line = next((ln for ln in text.splitlines() if ln.strip()), "")
    line = re.sub(r"https?://\S+|#\S+", "", line).strip()
    return cut(line, limit)


def fit(platform: str, v: dict, brand: dict) -> dict:
    """Ép biến thể vào giới hạn của nền tảng, gộp hashtag thương hiệu, tính sẵn ``text`` (chữ sẽ đăng)."""
    lim = LIMITS[platform]
    tags = prompts.hashtags([*(v.get("hashtags") or []), *prompts.hashtags(brand["profile"].get("default_hashtags"))])
    tags = tags[: lim["hashtags"]]
    if platform == "youtube":
        title = re.sub(r"[<>]", "", str(v.get("title") or "")).strip() or "Không có tiêu đề"
        desc = re.sub(r"[<>]", "", str(v.get("description") or "")).strip()
        tail = ("\n\n" + " ".join(tags)) if tags else ""
        desc = cut_bytes(desc, lim["description_bytes"] - len(tail.encode("utf-8"))) + tail
        return {"title": cut(title, lim["title"]), "description": desc, "hashtags": tags, "text": desc}
    caption = str(v.get("caption") or "").strip()
    tail = ("\n\n" + " ".join(tags)) if tags else ""
    room = (lim["caption"] if platform == "facebook" else lim["text"]) - len(tail)
    caption = cut(caption, room)
    return {"caption": caption, "hashtags": tags, "text": caption + tail}


def target_platforms(brand_id: int, wanted: list[str] | None = None) -> list[str]:
    """Nền tảng cần biến thể: theo yêu cầu; không thì theo kênh của thương hiệu; chưa có kênh nào thì cả 3."""
    if wanted:
        bad = [p for p in wanted if p not in PLATFORMS]
        if bad: raise ValueError(f"Nền tảng không hỗ trợ: {', '.join(bad)}")
        return [p for p in PLATFORMS if p in wanted]
    have = {CHANNEL_TO_PLATFORM.get(c["platform"]) for c in channels.list_channels(brand_id=brand_id)}
    return [p for p in PLATFORMS if p in have] or list(PLATFORMS)


def basic(content: dict, brand: dict, platforms: list[str]) -> dict:
    """Biến thể không cần AI: cắt ghép từ nội dung gốc."""
    body, tags = content["body"], content["meta"].get("hashtags") or []
    raw = {
        "facebook": {"caption": body, "hashtags": tags},
        "youtube": {"title": content["title"] or first_line_title(body), "description": cut(body, 600), "hashtags": tags},
        "tiktok": {"caption": first_line_title(body, 150), "hashtags": tags},
    }
    return {p: fit(p, raw[p], brand) for p in platforms}


def build_prompt(content: dict, brand: dict, platforms: list[str]) -> str:
    video_note = ""
    if content["kind"] == "video" and content["meta"].get("script"):
        video_note = ("Đây là mô tả của một VIDEO ngắn. Lời thoại trong video:\n<<<\n" + content["meta"]["script"][:4000]
                      + "\n>>>\nCaption/mô tả phải mời xem video, không chép lại toàn bộ lời thoại.\n")
    return f"""{prompts.brand_context(brand)}

Viết lại nội dung gốc dưới đây cho từng nền tảng: {", ".join(platforms)}.
CHỦ ĐỀ: {content["meta"].get("topic") or content["title"]}
Tiêu đề gốc: {content["title"]}
Nội dung gốc:
\"\"\"
{content["body"][:6000]}
\"\"\"
{video_note}
Quy tắc: giữ đúng thông tin, đúng giọng văn thương hiệu; mỗi nền tảng một cách viết hợp người xem nền tảng đó;
không chèn link; hashtag để trong mảng "hashtags", không viết trong caption/description.

Trả về DUY NHẤT JSON: {{"variants":{{{",".join(GUIDE[p] for p in platforms)}}}}}"""


def generate(content_id: int, platforms: list[str] | None = None, use_ai: bool = True,
             provider: str | None = None, model: str | None = None) -> dict:
    """Tạo biến thể, lưu vào ``meta.variants`` của nội dung (thay biến thể cũ của các nền tảng đó). Trả về nội dung."""
    content = store.get(content_id)
    brand = brands.get_brand(content["brand_id"])
    targets = target_platforms(brand["id"], platforms)
    if not content["body"].strip(): raise ValueError("Nội dung gốc đang trống")
    if use_ai:
        choice = prompts.ai_choice(brand, provider, model)
        data = providers.complete_json(build_prompt(content, brand, targets), SYSTEM,
                                       provider=choice.provider, model=choice.model, max_tokens=6000)
        got = data.get("variants") if isinstance(data.get("variants"), dict) else {}
        fallback = basic(content, brand, targets)
        # Nền tảng AI bỏ sót → dùng bản cắt ghép, không để trống
        new = {p: fit(p, got[p], brand) if isinstance(got.get(p), dict) else fallback[p] for p in targets}
    else:
        new = basic(content, brand, targets)
    variants = {**(content["meta"].get("variants") or {}), **new}
    return store.update(content_id, {"meta": {"variants": variants}})
