// Lịch đăng theo tuần: mỗi ngày một cột; kéo thả bài sang ngày khác (giữ giờ); bấm bài để mở ở trang Duyệt.
import { api, h, isoLocal, PLATFORM_NAME, POST_STATUS, toast } from "../lib.js";

const DAYS = ["Th 2", "Th 3", "Th 4", "Th 5", "Th 6", "Th 7", "CN"];

function mondayOf(d) {
  const x = new Date(d); x.setHours(0, 0, 0, 0);
  x.setDate(x.getDate() - ((x.getDay() + 6) % 7));
  return x;
}

export async function render(root, { ctx, query }) {
  let start = query.get("week") ? mondayOf(new Date(query.get("week"))) : mondayOf(new Date());
  const head = h("div.row", { style: "justify-content:space-between" });
  const grid = h("div.calendar");

  const draw = async () => {
    const end = new Date(start); end.setDate(end.getDate() + 7);
    const brandQ = ctx.brandId ? `&brand_id=${ctx.brandId}` : "";
    const posts = (await api(`/api/posts?start=${encodeURIComponent(isoLocal(start))}&end=${encodeURIComponent(isoLocal(end))}` +
      `&status=pending_review,scheduled,publishing,published,failed${brandQ}`)).items;
    const last = new Date(end); last.setDate(last.getDate() - 1);
    head.replaceChildren(
      h("div.row", {},
        h("button.btn.ghost.small", { onclick: () => { start.setDate(start.getDate() - 7); draw(); } }, "‹ Tuần trước"),
        h("button.btn.ghost.small", { onclick: () => { start = mondayOf(new Date()); draw(); } }, "Tuần này"),
        h("button.btn.ghost.small", { onclick: () => { start.setDate(start.getDate() + 7); draw(); } }, "Tuần sau ›")),
      h("b", {}, `${start.toLocaleDateString("vi-VN")} – ${last.toLocaleDateString("vi-VN")}`),
      h("span.muted", {}, `${posts.length} bài`));
    const today = new Date().toDateString();
    grid.replaceChildren(...DAYS.map((name, i) => {
      const day = new Date(start); day.setDate(day.getDate() + i);
      const mine = posts.filter((p) => new Date(p.scheduled_at).toDateString() === day.toDateString());
      const col = h("div.cal-day" + (day.toDateString() === today ? ".today" : ""), {},
        h("div.cal-head", {}, `${name} ${day.getDate()}/${day.getMonth() + 1}`),
        ...mine.map((p) => {
          const t = new Date(p.scheduled_at);
          const movable = !["published", "publishing"].includes(p.status);
          return h("a.cal-post.st-" + p.status, { href: `#/review?post=${p.id}`, draggable: movable,
            title: `${POST_STATUS[p.status]} · ${p.brand_name || ""}`,
            ondragstart: (e) => e.dataTransfer.setData("text/plain", JSON.stringify({ id: p.id, at: p.scheduled_at })) },
            h("b", {}, t.toLocaleTimeString("vi-VN", { hour: "2-digit", minute: "2-digit" })), " ",
            `${PLATFORM_NAME[p.platform] || ""} · ${p.channel_name}`, h("div", {}, p.content_title || p.caption.slice(0, 60)));
        }),
        mine.length ? "" : h("div.muted", { style: "font-size:12px;padding:4px" }, "—"));
      // Thả bài vào ngày khác: giữ nguyên giờ, đổi ngày
      col.addEventListener("dragover", (e) => { e.preventDefault(); col.classList.add("drop"); });
      col.addEventListener("dragleave", () => col.classList.remove("drop"));
      col.addEventListener("drop", async (e) => {
        e.preventDefault(); col.classList.remove("drop");
        const { id, at } = JSON.parse(e.dataTransfer.getData("text/plain"));
        const old = new Date(at), next = new Date(day);
        next.setHours(old.getHours(), old.getMinutes(), 0, 0);
        if (next < new Date()) return toast("Không dời được vào quá khứ", "error");
        try { await api(`/api/posts/${id}`, { method: "PATCH", body: { scheduled_at: isoLocal(next) } }); toast("Đã dời bài"); }
        catch (err) { toast(err.message, "error"); }
        draw();
      });
      return col;
    }));
  };

  root.append(head, grid,
    h("p.muted", { style: "font-size:13px" }, "Kéo bài sang ngày khác để dời (giữ nguyên giờ). Bấm vào bài để sửa giờ, caption, duyệt."));
  await draw();
}
