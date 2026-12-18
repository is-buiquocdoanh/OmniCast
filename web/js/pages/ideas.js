// Ngân hàng ý tưởng của một thương hiệu: AI gợi ý, nhập tay (cảnh báo trùng), viết bài từ ý tưởng, bỏ / xoá.
import { aiPicker, api, h, pickBrand, toast, waitJob } from "../lib.js";

const STATUS = { new: "Mới", used: "Đã dùng", discarded: "Đã bỏ" };
const SOURCE = { ai: "AI", manual: "Nhập tay", research: "Nghiên cứu", content: "Từ nội dung" };

export async function render(root, { ctx }) {
  const brand = pickBrand(ctx, root, () => location.reload());
  if (!brand) return;
  const ai = await aiPicker();
  const listBox = h("div.stack");
  let filter = "new";

  const draw = async () => {
    const items = (await api(`/api/brands/${brand.id}/ideas`)).items;
    const shown = filter ? items.filter((i) => i.status === filter) : items;
    const tabs = h("div.row", {}, ...[["new", "Mới"], ["used", "Đã dùng"], ["discarded", "Đã bỏ"], ["", "Tất cả"]].map(([v, label]) =>
      h("button.btn.small" + (filter === v ? "" : ".ghost"), { onclick: () => { filter = v; draw(); } },
        `${label} (${v ? items.filter((i) => i.status === v).length : items.length})`)));
    listBox.replaceChildren(tabs, ...(shown.length ? shown.map(card) : [h("div.empty", {}, "Chưa có ý tưởng nào ở mục này.")]));
  };

  const act = (fn) => async () => { try { await fn(); await draw(); } catch (e) { toast(e.message, "error"); } };

  const card = (i) => h("div.card.idea", {},
    h("div.row", { style: "justify-content:space-between" },
      h("b", {}, i.title),
      h("span.row", {}, h("span.badge", {}, SOURCE[i.source] || i.source), h("span.badge", {}, STATUS[i.status]))),
    i.angle && h("div", {}, h("span.muted", {}, "Góc: "), i.angle),
    i.hook && h("div", {}, h("span.muted", {}, "Mở đầu: "), i.hook),
    i.why && h("div.muted", {}, i.why),
    h("div.row", { style: "margin-top:6px" },
      i.status !== "used" && h("a.btn.small", { href: `#/create?idea=${i.id}` }, "Viết bài"),
      i.status === "new" && h("button.btn.ghost.small", { onclick: act(() => api(`/api/ideas/${i.id}`, { method: "PATCH", body: { status: "discarded" } })) }, "Bỏ"),
      i.status === "discarded" && h("button.btn.ghost.small", { onclick: act(() => api(`/api/ideas/${i.id}`, { method: "PATCH", body: { status: "new" } })) }, "Lấy lại"),
      h("button.btn.ghost.small", { onclick: act(() => api(`/api/ideas/${i.id}`, { method: "DELETE" })) }, "Xoá")));

  // AI gợi ý
  const count = h("input", { type: "number", min: 1, max: 20, value: 5, style: "width:80px" });
  const direction = h("input", { placeholder: "Hướng muốn đi (tuỳ chọn), vd: mẹo cho người mới, xu hướng 2027", style: "flex:1;min-width:220px" });
  const status = h("div.muted");
  const go = h("button.btn", { onclick: async () => {
    go.disabled = true;
    try {
      const { job } = await api(`/api/brands/${brand.id}/ideas/suggest`, { method: "POST",
        body: { count: Number(count.value), direction: direction.value, ...ai.value() } });
      const done = await waitJob(job, (j) => { status.textContent = "⏳ " + (j.message || "Đang chờ…"); });
      status.textContent = `✅ Thêm ${done.result.items.length} ý tưởng mới.`;
      filter = "new"; await draw();
    } catch (e) { status.textContent = "❌ " + e.message; } finally { go.disabled = false; }
  } }, "✨ AI gợi ý");

  // Nhập tay + cảnh báo trùng khi gõ
  const manual = h("textarea", { placeholder: "Mỗi dòng một ý tưởng (dán cả danh sách đánh số cũng được)" });
  const warn = h("div.muted");
  let timer;
  manual.addEventListener("input", () => {
    clearTimeout(timer);
    timer = setTimeout(async () => {
      const last = manual.value.split("\n").filter((s) => s.trim()).pop() || "";
      if (last.trim().length < 4) { warn.textContent = ""; return; }
      const hits = (await api(`/api/brands/${brand.id}/ideas/check?title=${encodeURIComponent(last)}`)).items;
      warn.textContent = hits.length ? "⚠️ Giống cái đã có: " + hits.map((x) => `"${x.title}"`).join(", ") : "";
    }, 400);
  });
  const add = h("button.btn.ghost", { onclick: act(async () => {
    const r = await api(`/api/brands/${brand.id}/ideas`, { method: "POST", body: { lines: manual.value } });
    toast(`Đã thêm ${r.items.length}` + (r.skipped ? `, bỏ ${r.skipped} dòng trùng` : ""));
    manual.value = ""; warn.textContent = "";
  }) }, "Thêm");

  root.append(
    h("p.muted", {}, `Ngân hàng ý tưởng của `, h("b", {}, brand.name), ". AI gợi ý theo hồ sơ thương hiệu và tránh những gì đã có."),
    h("div.grid", { style: "grid-template-columns:repeat(auto-fit,minmax(320px,1fr))" },
      h("div.card.stack", {}, h("h3", {}, "AI gợi ý"), h("div.row", {}, h("label.field", {}, "Số lượng", count), direction), ai.el, h("div.row", {}, go), status),
      h("div.card.stack", {}, h("h3", {}, "Nhập tay"), manual, warn, h("div.row", {}, add))),
    h("h3", {}, "Danh sách"), listBox,
  );
  await draw();
}
