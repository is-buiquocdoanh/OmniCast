"""Ngân hàng ý tưởng theo thương hiệu: AI gợi ý, người dùng nhập tay; chống trùng trong cùng thương hiệu.

So khớp chủ đề chép từ ClipForge ``content/topics.py`` (bỏ dấu, bỏ từ dừng, đếm từ khoá chung).
"""
from __future__ import annotations

import re
import unicodedata

from omnicast.ai import providers
from omnicast.brands import service as brands
from omnicast.content import prompts, store
from omnicast.storage import db

STATUSES = ("new", "used", "discarded")
# Từ không mang nghĩa chủ đề — bỏ khi so khớp (đã bỏ dấu). "do" cũng bỏ: đo / đỏ / đồ / do đều thành "do"
STOP = set("""la gi va voi cua cho trong tren duoi bang cach nao the nhu sao lam vi khi thi ma de co khong mot cac nhung
duoc den tu ra vao ve hay hoac nay kieu do ban phan tich nguyen ly hoat dong tai giai thich so sanh
what how why is the a an of to in on for and vs with""".split())

SYSTEM = ("Bạn là biên tập viên nội dung mạng xã hội. Bạn chọn chủ đề vừa hút người xem vừa đúng lĩnh vực của thương hiệu, "
          "đủ cụ thể để làm một bài viết hoặc video ngắn. Chỉ trả JSON.")

PROMPT = """{context}

Đề xuất ý tưởng nội dung mới cho thương hiệu trên.
SỐ Ý TƯỞNG: {n}
{direction}
Tiêu chí:
- Mỗi ý tưởng đúng MỘT câu hỏi/khái niệm/câu chuyện, đào sâu được (không phải "tổng quan về X").
- Đúng lĩnh vực và đối tượng của thương hiệu; người xem tò mò ngay (nỗi đau, hiểu lầm, con số bất ngờ, so sánh, mẹo).
- Đa dạng: không đưa 2 ý tưởng gần nhau.{web}{avoid}

Trả về DUY NHẤT JSON: {{"ideas":[{{"title":"đề bài ngắn gọn","angle":"góc khai thác / câu hỏi trung tâm",
"hook":"câu mở đầu thu hút","why":"vì sao đáng làm (1 câu)"}}]}}"""


def norm(text: str) -> str:
    """Chữ thường, bỏ dấu, bỏ ký tự đặc biệt; 'ros2' = 'ros 2'."""
    s = text.replace("đ", "d").replace("Đ", "D").replace("*", " star ")
    s = "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn").lower()
    s = re.sub(r"([a-z])(\d)", r"\1 \2", s)
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def words(text: str) -> set[str]:
    s = re.sub(r"\bban do\b", "bando", norm(text))      # "bản đồ" và "đo" bỏ dấu đều thành "do"
    return {w for w in s.split() if w not in STOP and (len(w) > 1 or w.isdigit())}


def score(a: str, b: str) -> float:
    """Độ giống 0–1 theo từ khoá chung (cần ≥ 2 từ chung, hoặc trùng hết khi chỉ có 1 từ), so với chủ đề ngắn hơn."""
    wa, wb = words(a), words(b)
    if not wa or not wb:
        return 0.0
    common = len(wa & wb)
    if common < min(2, len(wa), len(wb)):
        return 0.0
    return common / min(len(wa), len(wb))


def clean_line(line: str) -> str:
    """Bỏ số thứ tự/gạch đầu dòng khi dán danh sách: '1. ROS 2 là gì' → 'ROS 2 là gì'."""
    return re.sub(r"^\s*(?:\d+\s*[.)\-:]|[-*•+])\s*", "", line).strip()


def _row(row) -> dict:
    return dict(row)


def list_ideas(brand_id: int, status: str | None = None) -> list[dict]:
    sql, args = "SELECT * FROM ideas WHERE brand_id = ?", [brand_id]
    if status:
        sql += " AND status = ?"; args.append(status)
    with db.connect() as conn:
        return [_row(r) for r in conn.execute(sql + " ORDER BY (status = 'new') DESC, id DESC", args)]


def get(idea_id: int) -> dict:
    with db.connect() as conn:
        row = conn.execute("SELECT * FROM ideas WHERE id = ?", (idea_id,)).fetchone()
    if not row: raise LookupError("Không tìm thấy ý tưởng")
    return _row(row)


def similar(brand_id: int, title: str, threshold: float = 0.6, limit: int = 5) -> list[dict]:
    """Ý tưởng/nội dung đã có của thương hiệu giống ``title`` (giống nhất trước)."""
    pool = [{"kind": "idea", "id": i["id"], "title": i["title"], "status": i["status"]} for i in list_ideas(brand_id)]
    pool += [{"kind": "content", "id": None, "title": t, "status": "done"} for t in store.recent_titles(brand_id, 300)]
    hits = [(score(title, p["title"]), p) for p in pool]
    return [{**p, "score": round(s, 2)} for s, p in sorted(hits, key=lambda x: -x[0]) if s >= threshold][:limit]


def add(brand_id: int, items: list[dict | str] | str, source: str = "manual") -> list[dict]:
    """Thêm ý tưởng; bỏ dòng trống và cái trùng y hệt (sau chuẩn hoá) trong cùng thương hiệu. Trả về cái vừa thêm."""
    brands.get_brand(brand_id)
    if isinstance(items, str):
        items = items.splitlines()
    now, added = db.now_iso(), []
    with db.connect() as conn:
        have = {r[0] for r in conn.execute("SELECT norm FROM ideas WHERE brand_id = ?", (brand_id,))}
        for it in items:
            it = {"title": it} if isinstance(it, str) else dict(it)
            title = clean_line(str(it.get("title") or ""))[:300]
            key = norm(title)
            if not key or key in have:
                continue
            have.add(key)
            cur = conn.execute(
                "INSERT INTO ideas (brand_id, title, norm, angle, hook, why, source, source_url, notes, created_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (brand_id, title, key, *(str(it.get(k) or "").strip()[:500] for k in ("angle", "hook", "why")),
                 source, str(it.get("source_url") or ""), str(it.get("notes") or ""), now))
            added.append(get_in(conn, cur.lastrowid))
    return added


def get_in(conn, idea_id: int) -> dict:
    return _row(conn.execute("SELECT * FROM ideas WHERE id = ?", (idea_id,)).fetchone())


def update(idea_id: int, changes: dict) -> dict:
    idea = get(idea_id)
    fields: dict = {}
    if "title" in changes:
        title = clean_line(changes["title"] or "")
        if not title: raise ValueError("Ý tưởng không được để trống")
        fields.update(title=title[:300], norm=norm(title))
    for key in ("angle", "hook", "why", "notes"):
        if key in changes: fields[key] = str(changes[key] or "")
    if "status" in changes:
        if changes["status"] not in STATUSES: raise ValueError("Trạng thái ý tưởng không hợp lệ")
        fields["status"] = changes["status"]
    if not fields: return idea
    with db.connect() as conn:
        if "norm" in fields and conn.execute("SELECT 1 FROM ideas WHERE brand_id = ? AND norm = ? AND id != ?",
                                             (idea["brand_id"], fields["norm"], idea_id)).fetchone():
            raise ValueError("Thương hiệu này đã có ý tưởng y hệt")
        conn.execute(f"UPDATE ideas SET {', '.join(f'{k} = ?' for k in fields)} WHERE id = ?", (*fields.values(), idea_id))
    return get(idea_id)


def mark_used(idea_id: int, content_id: int) -> None:
    with db.connect() as conn:
        conn.execute("UPDATE ideas SET status = 'used', used_content_id = ? WHERE id = ?", (content_id, idea_id))


def delete(idea_id: int) -> None:
    get(idea_id)
    with db.connect() as conn:
        conn.execute("DELETE FROM ideas WHERE id = ?", (idea_id,))


def avoid_block(brand_id: int, limit: int = 120) -> str:
    """Đoạn đưa vào prompt để AI không đề xuất lại ý tưởng/nội dung đã có."""
    seen = [i["title"] for i in list_ideas(brand_id)][:limit] + store.recent_titles(brand_id, limit)
    if not seen:
        return ""
    return ("\n\nĐÃ CÓ (không đề xuất lại, kể cả gần giống; nếu cùng đề tài thì phải là góc nhìn hoàn toàn mới):\n"
            + "\n".join(f"- {t}" for t in dict.fromkeys(seen)))


def suggest(brand_id: int, count: int = 5, direction: str = "", provider: str | None = None,
            model: str | None = None) -> list[dict]:
    """AI gợi ý ``count`` ý tưởng mới (đã lọc trùng) và lưu vào ngân hàng ý tưởng."""
    brand = brands.get_brand(brand_id)
    count = max(1, min(int(count or 5), 20))
    choice = prompts.ai_choice(brand, provider, model)
    web = providers.has_web(choice.provider)
    prompt = PROMPT.format(
        context=prompts.brand_context(brand), n=count + 3,
        direction=f"Hướng người dùng muốn (ưu tiên): {direction.strip()}" if direction.strip() else "",
        web="\n- Bạn có công cụ tra web: tra nhanh xem gần đây lĩnh vực này có gì mới, đang được bàn." if web else "",
        avoid=avoid_block(brand_id))
    data = providers.complete_json(prompt, SYSTEM, provider=choice.provider, model=choice.model, max_tokens=6000, web=web)
    picked: list[dict] = []
    for it in data.get("ideas") or []:
        if not isinstance(it, dict) or not str(it.get("title") or "").strip():
            continue
        title = str(it["title"]).strip()
        if similar(brand_id, title) or any(score(title, p["title"]) >= 0.6 for p in picked):
            continue                       # AI vẫn lỡ đề xuất cái đã có / trùng nhau
        picked.append(it)
        if len(picked) >= count:
            break
    if not picked:
        raise ValueError("AI chỉ đề xuất ý tưởng trùng với cái đã có — thử nhập hướng khác.")
    return add(brand_id, picked, source="ai")
