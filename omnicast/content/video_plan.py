"""AI viết gói tiền kỳ cho video ngắn theo hồ sơ thương hiệu: kịch bản, phân cảnh, phụ đề có mốc thời gian, metadata.

Gốc: ClipForge ``studio/content/video_plan.py`` (545be41) — chỉ viết về công nghệ. OmniCast đưa ``brand_context`` vào prompt
(lĩnh vực, giọng văn, từ cấm, lời kêu gọi…) và chống lặp theo từng thương hiệu (``ideas.avoid_block``).
Kết quả lưu thành một dự án ``workspace/projects/video_<id>/`` (scene_plan.json, cues.json, subtitles.srt, metadata.json).
"""
from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any

from omnicast import config
from omnicast.ai import providers
from omnicast.content import ideas, prompts
from omnicast.media import render

SYSTEM = ("Bạn là biên kịch video ngắn (TikTok/Reels/Shorts) tiếng Việt. Viết lời thoại tự nhiên, đúng giọng thương hiệu, "
          "chính xác, không bịa số liệu hay sự kiện, không tạo lời chứng thực giả. Chỉ trả JSON.")


def srt_time(seconds: float) -> str:
    ms = max(0, round(seconds * 1000))
    h, rem = divmod(ms, 3_600_000)
    m, rem = divmod(rem, 60_000)
    s, ms = divmod(rem, 1000)
    return f"{h:02}:{m:02}:{s:02},{ms:03}"


def build_prompt(brand: dict, topic: str, duration: int, angle: str = "", extra: str = "") -> str:
    cta = (brand.get("profile") or {}).get("cta") or "theo dõi kênh"
    return f"""{prompts.brand_context(brand)}

Tạo gói tiền kỳ cho MỘT video ngắn dọc 9:16 tiếng Việt (giọng đọc AI sẽ đọc lời thoại, chữ hiện trên các cảnh).
CHỦ ĐỀ: {topic.strip()}
{f"Góc khai thác: {angle.strip()}" if angle.strip() else ""}
Thời lượng mục tiêu: {duration} giây
{f"YÊU CẦU BỔ SUNG CỦA NGƯỜI DÙNG (bắt buộc tuân thủ):{chr(10)}{extra.strip()}" if extra.strip() else ""}

Trả về DUY NHẤT một JSON object, không markdown, đúng cấu trúc:
{{"title":"tiêu đề video ≤ 70 ký tự","description":"mô tả đăng bài 1-3 câu","hashtags":["#..."],"script":"lời thoại hoàn chỉnh",
"scenes":[{{"start":0,"end":5,"visual_type":"{"|".join(render.VISUALS)}","visual_title":"tiêu đề ngắn ≤ 6 từ","visual_body":"chú thích ≤ 12 từ"}}],
"cues":[{{"start":0.0,"end":3.0,"text":"một câu lời thoại"}}],"pronunciation_notes":["..."],"content_notes":"nguồn / lưu ý"}}

Yêu cầu:
- 3 giây đầu phải có câu mở cuốn hút; kết bằng lời kêu gọi: {cta}.
- cues nối nhau theo thứ tự, không chồng lấn, phủ gần hết thời lượng; mỗi cue ≤ 4 tiếng/giây (đọc kịp).
- Thuật ngữ tiếng Anh khó đọc thì viết theo cách đọc tiếng Việt trong lời thoại.
- 3–6 scenes trải đều thời lượng; visual_type chọn biểu tượng hợp nội dung cảnh.{ideas.avoid_block(brand["id"])}"""


def validate_cues(cues: Any) -> list[dict]:
    if not isinstance(cues, list) or not cues:
        raise ValueError("Gói video cần có ít nhất một câu phụ đề.")
    out, prev_end = [], 0.0
    for i, cue in enumerate(cues, 1):
        try:
            start, end, text = float(cue["start"]), float(cue["end"]), str(cue["text"]).strip()
        except (KeyError, TypeError, ValueError):
            raise ValueError(f"Câu phụ đề số {i} thiếu mốc thời gian hoặc lời thoại.") from None
        if not text or start < 0 or end <= start or (i > 1 and start < prev_end):
            raise ValueError(f"Mốc thời gian câu phụ đề số {i} không hợp lệ hoặc bị chồng lấn.")
        prev_end = end
        out.append({"start": start, "end": end, "text": text})
    return out


def write_srt(cues: list[dict], path: Path) -> Path:
    path.write_text("\n".join(f"{i}\n{srt_time(c['start'])} --> {srt_time(c['end'])}\n{c['text']}\n"
                              for i, c in enumerate(cues, 1)), encoding="utf-8")
    return path


def generate(brand: dict, topic: str, duration: int = 45, angle: str = "", extra: str = "",
             provider: str | None = None, model: str | None = None) -> dict:
    """Gọi AI, kiểm tra kết quả, lưu thành dự án. Trả về ``{"project": Path, "metadata": {...}, "ai": "..."}``."""
    if not topic.strip():
        raise ValueError("Hãy nhập chủ đề video.")
    duration = max(15, min(int(duration), 180))
    choice = prompts.ai_choice(brand, provider, model)
    data = providers.complete_json(build_prompt(brand, topic, duration, angle, extra), SYSTEM,
                                   provider=choice.provider, model=choice.model, max_tokens=8000)
    cues = validate_cues(data.get("cues"))
    scenes = data.get("scenes")
    if not isinstance(scenes, list) or not scenes or not all(isinstance(s, dict) for s in scenes):
        raise ValueError("Gói video cần có ít nhất một phân cảnh.")
    folder = config.projects() / f"video_{uuid.uuid4().hex[:10]}"
    folder.mkdir(parents=True)
    write_srt(cues, folder / "subtitles.srt")
    (folder / "script.md").write_text(f"# {data.get('title', 'Kịch bản video')}\n\n{data.get('script', '')}\n", encoding="utf-8")
    (folder / "scene_plan.json").write_text(json.dumps(scenes, ensure_ascii=False, indent=2), encoding="utf-8")
    (folder / "cues.json").write_text(json.dumps(cues, ensure_ascii=False, indent=2), encoding="utf-8")
    metadata = {k: data.get(k) for k in ("title", "description", "hashtags", "script", "pronunciation_notes", "content_notes")}
    metadata.update({"topic": topic.strip(), "duration_seconds": duration, "language": "vi", "brand_id": brand["id"]})
    (folder / "metadata.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"project": folder, "metadata": metadata, "ai": f"{choice.provider}/{choice.model}"}


def project_dir(project_id: str) -> Path:
    """Mã dự án → thư mục (chống path traversal)."""
    if not project_id or Path(project_id).name != project_id:
        raise ValueError("Mã dự án không hợp lệ.")
    root = config.projects().resolve()
    path = (root / project_id).resolve()
    if path.parent != root or not path.is_dir():
        raise LookupError("Không tìm thấy dự án video.")
    return path


def load(project: Path) -> dict:
    """Dữ liệu dự án cho Studio: phụ đề + metadata."""
    read = lambda n: json.loads((project / n).read_text(encoding="utf-8")) if (project / n).is_file() else None
    return {"id": project.name, "cues": read("cues.json") or [], "scenes": read("scene_plan.json") or [],
            "metadata": read("metadata.json") or {}}
