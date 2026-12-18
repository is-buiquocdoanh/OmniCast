// Thư viện video: mọi MP4 trong output/ (video AI dựng, Studio xuất). Xem, tạo nội dung để đăng cho thương hiệu.
import { api, h, toast } from "../lib.js";

const size = (b) => (b > 1048576 ? (b / 1048576).toFixed(1) + " MB" : Math.round(b / 1024) + " KB");

export async function render(root, { ctx }) {
  const items = (await api("/api/videos/library")).items;
  const brandSel = () => h("select", {}, ...ctx.brands.map((b) => new Option(b.name, b.id)));
  root.append(h("p.muted", {}, "Video thành phẩm trong thư mục output (video AI dựng, video xuất từ ",
    h("a", { href: "#/studio" }, "Studio"), "). Video chưa thuộc nội dung nào có thể tạo thành nội dung để đăng."));
  if (!items.length) return root.append(h("div.card.empty", {}, "Chưa có video nào. Vào Tạo nội dung → Video, hoặc Studio."));
  root.append(h("div.grid.library", {}, ...items.map((v) => {
    const player = h("video", { src: v.url, controls: true, preload: "none", poster: v.thumb || undefined });
    const title = h("input", { placeholder: "Tiêu đề nội dung", value: v.name.replace(/\.mp4$/, "") });
    const sel = brandSel();
    if (ctx.brandId) sel.value = ctx.brandId;
    const make = h("button.btn.small", { onclick: async () => {
      if (!sel.value) return toast("Chưa có thương hiệu", "error");
      make.disabled = true;
      try {
        const c = await api("/api/videos/import", { method: "POST", body: { brand_id: Number(sel.value), ref: v.ref, title: title.value } });
        toast("Đã tạo nội dung — mở để đăng");
        localStorage.setItem("omni.brand", sel.value);
        location.hash = `#/create?open=${c.id}`;
      } catch (e) { toast(e.message, "error"); make.disabled = false; }
    } }, "Tạo nội dung để đăng");
    return h("div.card.stack", {}, player, h("b", { style: "overflow-wrap:anywhere;font-size:13px" }, v.name),
      h("div.muted", { style: "font-size:12px" }, size(v.size)),
      v.contents.length
        ? h("div", {}, "Đang dùng ở nội dung: ", ...v.contents.map((id) => h("a", { href: `#/create?open=${id}`, style: "margin-right:6px" }, "#" + id)))
        : ctx.brands.length ? h("div.stack", {}, title, h("div.row", {}, sel, make)) : "",
      h("a.muted", { href: v.url, download: v.name, style: "font-size:12px" }, "⬇ Tải về"));
  })));
}
