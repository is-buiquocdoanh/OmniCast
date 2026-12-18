// Duyệt & đăng: bài đăng theo trạng thái; sửa caption / tiêu đề / giờ; duyệt, đăng ngay, thử lại; TikTok xác nhận từng bài.
import { api, fmtTime, fromInput, h, PLATFORM_NAME, POST_STATUS, toast, toInput } from "../lib.js";

const TABS = [["pending_review", "Chờ duyệt"], ["scheduled", "Đã lên lịch"], ["failed", "Lỗi"], ["published", "Đã đăng"]];

export async function render(root, { ctx, query }) {
  let tab = query.get("tab") || "pending_review";
  const focus = Number(query.get("post")) || null;
  const box = h("div.stack");

  const draw = async () => {
    const brandQ = ctx.brandId ? `&brand_id=${ctx.brandId}` : "";
    const all = (await api(`/api/posts?status=pending_review,scheduled,failed,published,publishing${brandQ}`)).items;
    if (focus && all.some((p) => p.id === focus)) tab = all.find((p) => p.id === focus).status;
    let items = all.filter((p) => p.status === tab || (tab === "scheduled" && p.status === "publishing"));
    if (tab === "published") items = items.reverse().slice(0, 100);
    box.replaceChildren(
      h("div.row", {}, ...TABS.map(([v, label]) => h("button.btn.small" + (tab === v ? "" : ".ghost"),
        { onclick: () => { tab = v; draw(); } }, `${label} (${all.filter((p) => p.status === v).length})`))),
      ...(items.length ? items.map(card) : [h("div.card.empty", {}, tab === "pending_review"
        ? "Không có bài nào chờ duyệt. Tạo bài đăng ở trang Tạo nội dung → Đăng lên kênh." : "Không có bài nào.")]));
    if (focus) document.getElementById("post-" + focus)?.scrollIntoView({ block: "center" });
  };
  const run = (fn) => async () => { try { await fn(); } catch (e) { toast(e.message, "error"); } await draw(); };

  function card(p) {
    const locked = p.status === "published" || p.status === "publishing";
    const when = h("input", { type: "datetime-local", value: toInput(p.scheduled_at), disabled: locked });
    const caption = h("textarea", { value: p.caption, disabled: locked, style: "min-height:120px" });
    const title = p.platform === "youtube_channel" ? h("input", { value: p.title, maxLength: 100, disabled: locked }) : null;
    let privacy = null;
    if (p.platform === "youtube_channel") {
      privacy = h("select", { disabled: locked }, new Option("Riêng tư", "private"), new Option("Không công khai", "unlisted"), new Option("Công khai", "public"));
      privacy.value = p.options.privacy || "private";
    }
    const save = async () => {
      const body = { caption: caption.value, scheduled_at: fromInput(when.value) };
      if (title) body.title = title.value;
      if (privacy) body.options = { privacy: privacy.value };
      await api(`/api/posts/${p.id}`, { method: "PATCH", body });
    };
    const publish = async () => {
      await save();
      if (p.needs_confirm) return tiktokConfirm(p);
      const r = await api(`/api/posts/${p.id}/publish`, { method: "POST", body: {} });
      r.status === "published" ? toast("✅ Đã đăng lên " + p.channel_name) : toast("❌ " + r.error, "error");
    };
    const btn = (label, fn, cls = ".ghost") => h("button.btn.small" + cls, { onclick: run(fn) }, label);
    const actions = {
      pending_review: [btn("Lưu", save), btn("Duyệt", async () => { await save(); await api(`/api/posts/${p.id}/approve`, { method: "POST", body: { scheduled_at: fromInput(when.value) } }); toast("Đã duyệt — sẽ đăng lúc " + fmtTime(fromInput(when.value))); }, ""),
        btn(p.needs_confirm ? "Xác nhận & đăng ngay" : "Duyệt & đăng ngay", publish)],
      scheduled: [btn("Lưu", save), btn("Bỏ duyệt", () => api(`/api/posts/${p.id}/unapprove`, { method: "POST" })),
        btn(p.needs_confirm ? "Xác nhận & đăng" : "Đăng ngay", publish, "")],
      failed: [btn("Lưu", save), btn("Thử lại ngay", publish, ""),
        btn("Lên lịch lại", async () => { await save(); await api(`/api/posts/${p.id}/approve`, { method: "POST", body: { scheduled_at: fromInput(when.value) } }); })],
      published: [], publishing: [],
    }[p.status];
    if (!locked) actions.push(btn("Xoá", async () => { if (confirm("Xoá bài đăng này?")) await api(`/api/posts/${p.id}`, { method: "DELETE" }); }));
    return h("div.card.stack.post" + (p.id === focus ? ".focus" : ""), { id: "post-" + p.id },
      h("div.row", { style: "justify-content:space-between" },
        h("div", {}, h("span.badge", {}, PLATFORM_NAME[p.platform] || p.platform), " ", h("b", {}, p.channel_name),
          h("span.muted", {}, ` · ${p.brand_name || ""} · ${p.content_title || ""}`)),
        h("span.row", {}, p.needs_confirm ? h("span.badge.warn", {}, "Cần xác nhận TikTok") : "",
          p.platform === "tiktok_account" && !p.needs_confirm ? h("span.badge", {}, "Hộp nháp") : "",
          h("span.badge.st-" + p.status, {}, POST_STATUS[p.status]))),
      p.error ? h("div", { style: "color:var(--danger)" }, "⚠️ " + p.error) : "",
      p.status === "published" ? h("div", {}, "✅ Đăng lúc " + fmtTime(p.published_at) + " ",
        p.external_url ? h("a", { href: p.external_url, target: "_blank", rel: "noopener" }, "Mở bài") : "",
        p.result_note ? h("span.muted", {}, " · " + p.result_note) : "") : "",
      h("div.grid", { style: "grid-template-columns:repeat(auto-fit,minmax(220px,1fr))" },
        h("label.field", {}, "Giờ đăng", when), title && h("label.field", {}, "Tiêu đề YouTube", title),
        privacy && h("label.field", {}, "Quyền riêng tư", privacy)),
      p.kind === "video" && p.media_path.startsWith("output:")
        ? h("video", { src: "/out/" + encodeURIComponent(p.media_path.slice(7)), controls: true, preload: "metadata",
            style: "max-height:320px;max-width:100%;background:#000;border-radius:8px" }) : "",
      h("label.field", {}, `Caption (${p.caption.length} ký tự)`, caption),
      h("div.row", {}, ...actions));
  }

  // Quy định TikTok Direct Post: hiện tài khoản, người dùng TỰ chọn quyền riêng tư (không chọn sẵn), đồng ý, xác nhận từng bài
  async function tiktokConfirm(p) {
    const info = await api(`/api/channels/${p.channel_id}/tiktok-creator`);
    const NAMES = { PUBLIC_TO_EVERYONE: "Mọi người", MUTUAL_FOLLOW_FRIENDS: "Bạn bè", FOLLOWER_OF_CREATOR: "Người theo dõi", SELF_ONLY: "Chỉ mình tôi" };
    const privacy = h("select", {}, new Option("— chọn quyền riêng tư —", ""),
      ...(info.privacy_level_options || []).map((o) => new Option(NAMES[o] || o, o)));
    const agree = h("input", { type: "checkbox" });
    const dlg = h("dialog.card.stack", { style: "max-width:460px" },
      h("h3", {}, "Đăng lên TikTok"),
      h("div.row", {}, info.creator_avatar_url ? h("img", { src: info.creator_avatar_url, width: 40, height: 40, style: "border-radius:50%" }) : "",
        h("b", {}, info.creator_nickname || info.creator_username || p.channel_name)),
      h("label.field", {}, "Ai được xem video này?", privacy),
      h("label.row", {}, agree, "Bằng việc đăng, tôi đồng ý với Chính sách nội dung âm nhạc của TikTok (Music Usage Confirmation)."),
      h("div.muted", { style: "font-size:13px" }, "Video có thể mất vài phút để xử lý trước khi hiện trên hồ sơ."),
      h("div.row", {},
        h("button.btn", { onclick: async () => {
          if (!privacy.value) return toast("Hãy chọn quyền riêng tư", "error");
          if (!agree.checked) return toast("Hãy tick đồng ý", "error");
          dlg.close(); dlg.remove();
          try {
            const r = await api(`/api/posts/${p.id}/publish`, { method: "POST", body: { confirm: { privacy: privacy.value } } });
            r.status === "published" ? toast("✅ Đã gửi lên TikTok") : toast("❌ " + r.error, "error");
          } catch (e) { toast(e.message, "error"); }
          draw();
        } }, "Đăng"),
        h("button.btn.ghost", { onclick: () => { dlg.close(); dlg.remove(); } }, "Huỷ")));
    document.body.append(dlg);
    dlg.showModal();
  }

  root.append(h("p.muted", {}, ctx.brandId ? "Đang lọc theo thương hiệu đã chọn ở góc trên." : "Tất cả thương hiệu."), box);
  await draw();
}
