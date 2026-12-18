"""Engine bài viết: AI viết bài mạng xã hội theo hồ sơ thương hiệu, từ một chủ đề hoặc một ý tưởng trong ngân hàng.

Ý tưởng prompt chép từ ClipForge ``content/article.py``; phần "Fanpage công nghệ" thay bằng ``brand_context``.
Bài viết từ nguồn tin (repo GitHub, RSS…) đến ở Giai đoạn 4 cùng phần nghiên cứu nguồn.
"""
from __future__ import annotations

from omnicast.ai import providers
from omnicast.brands import service as brands
from omnicast.content import ideas, prompts, store

SYSTEM = ("Bạn là người viết nội dung mạng xã hội chuyên nghiệp cho thương hiệu được mô tả trong yêu cầu. Văn phong tự nhiên, "
          "không giật tít, không dùng markdown (Facebook không hiển thị **đậm**, # tiêu đề). Không bịa số liệu, tính năng "
          "hay trích dẫn; không chắc con số thì diễn đạt định tính.")

LENGTHS = {"short": "ngắn, 60–120 chữ", "medium": "vừa, 150–250 chữ", "long": "dài, 300–500 chữ"}


def build_prompt(brand: dict, topic: str, angle: str = "", extra: str = "", length: str = "medium") -> str:
    recent = store.recent_titles(brand["id"], 30)
    avoid = ("\n\nBài đã đăng gần đây (đừng lặp lại ý, cách mở bài):\n" + "\n".join(f"- {t}" for t in recent)) if recent else ""
    return f"""{prompts.brand_context(brand)}

Viết MỘT bài đăng mạng xã hội cho thương hiệu trên.
CHỦ ĐỀ: {topic}
{f"Góc khai thác: {angle}" if angle else ""}
Độ dài: {LENGTHS.get(length, LENGTHS["medium"])}

Quy tắc trình bày mặc định (văn phong mẫu ở trên, nếu có, được ưu tiên hơn):
- Dòng đầu là câu mở thu hút; sau đó giải thích rõ ràng, có ví dụ thực tế đúng lĩnh vực của thương hiệu.
- Chia đoạn ngắn, dễ đọc trên điện thoại; emoji vừa phải.
- Kết bằng một câu hỏi gợi thảo luận hoặc lời kêu gọi hành động.
- Không chèn link. Hashtag để riêng trong mảng "hashtags" (3–6 cái), KHÔNG viết hashtag trong "message".{avoid}
{f"{chr(10)}YÊU CẦU BỔ SUNG CỦA NGƯỜI DÙNG (bắt buộc tuân thủ):{chr(10)}{extra.strip()}" if extra.strip() else ""}

Trả về DUY NHẤT JSON: {{"title":"tiêu đề ngắn để quản lý","message":"toàn văn bài đăng (không hashtag)","hashtags":["#..."]}}"""


def write(brand_id: int, topic: str = "", idea_id: int | None = None, extra: str = "", length: str = "medium",
          provider: str | None = None, model: str | None = None) -> dict:
    """Viết bài và lưu thành nội dung (``contents``, kind=article). Có ``idea_id`` thì đánh dấu ý tưởng đã dùng."""
    brand = brands.get_brand(brand_id)
    angle = ""
    if idea_id:
        idea = ideas.get(idea_id)
        if idea["brand_id"] != brand_id: raise ValueError("Ý tưởng không thuộc thương hiệu này")
        topic, angle = topic.strip() or idea["title"], idea["angle"]
    topic = topic.strip()
    if not topic: raise ValueError("Hãy nhập chủ đề hoặc chọn một ý tưởng")
    choice = prompts.ai_choice(brand, provider, model)
    data = providers.complete_json(build_prompt(brand, topic, angle, extra, length), SYSTEM,
                                   provider=choice.provider, model=choice.model, max_tokens=6000)
    message = str(data.get("message") or "").strip()
    if len(message) < 40:
        raise ValueError("AI trả về bài viết quá ngắn — thử lại hoặc đổi AI.")
    tags = prompts.hashtags([*(data.get("hashtags") or []), *prompts.hashtags((brand["profile"]).get("default_hashtags"))])
    warnings = [f"Có từ cấm: {', '.join(found)}"] if (found := prompts.banned_found(brand, message)) else []
    content = store.create(brand_id, "article", str(data.get("title") or topic).strip()[:300] or topic, message,
                           idea_id=idea_id, engine="article",
                           meta={"topic": topic, "hashtags": tags, "ai": f"{choice.provider}/{choice.model}",
                                 "extra": extra.strip(), "warnings": warnings})
    if idea_id:
        ideas.mark_used(idea_id, content["id"])
    return content
