// Kết nối: app của từng nền tảng (client id/secret + Redirect URI), kết nối nhiều tài khoản, kênh lấy về → gán thương hiệu.
import { api, copy, h, PLATFORM_NAME, toast } from "../lib.js";

const FIELD_LABEL = { app_id: "App ID", app_secret: "App Secret", graph_version: "Graph API version (trống = v26.0)",
  client_id: "Client ID", client_secret: "Client Secret", daily_quota: "Hạn mức API/ngày (trống = 10000)",
  client_key: "Client Key", audited: "App đã được TikTok audit? (để trống nếu chưa)" };
const HELP = {
  facebook: ["Tạo app tại developers.facebook.com → loại Business → thêm sản phẩm Facebook Login.",
    "Dán Redirect URI bên dưới vào Facebook Login → Settings → Valid OAuth Redirect URIs.",
    "Một lần kết nối lấy về TẤT CẢ Page bạn quản lý. App phải ở chế độ Live thì người khác mới thấy bài."],
  youtube: ["Google Cloud Console → bật YouTube Data API v3 → OAuth client loại Web application.",
    "Dán Redirect URI vào Authorized redirect URIs. Màn hình đồng ý để In production (Testing chỉ giữ đăng nhập 7 ngày).",
    "Mỗi lần kết nối chọn MỘT kênh trên màn hình Google; muốn thêm kênh thì bấm kết nối lần nữa. Hạn mức ~6 video/ngày dùng chung mọi kênh."],
  tiktok: ["developers.tiktok.com → tạo app, thêm Login Kit + Content Posting API (scope video.upload, video.publish).",
    "Dán Redirect URI vào Login Kit. Mỗi lần kết nối là một tài khoản TikTok.",
    "Tự động hoá chỉ gửi vào HỘP NHÁP; đăng thẳng phải xác nhận từng bài (quy định TikTok)."],
};

export async function render(root, { ctx }) {
  const draw = async () => {
    const [data, all] = await Promise.all([api("/api/connections"), api("/api/channels")]);
    await ctx.reloadBrands();
    const orphan = all.items.filter((c) => !c.connection_id);
    root.replaceChildren(
      h("div.card.stack", {}, h("h3", {}, "Kết nối tài khoản"),
        h("p.muted", { style: "margin:0" }, "Mở cửa sổ đăng nhập của nền tảng. Xong thì kênh hiện ở dưới — gán vào thương hiệu để đăng."),
        h("div.row", {}, ...["facebook", "youtube", "tiktok"].map((p) => h("button.btn", { onclick: () => connect(p) },
          `+ ${data.apps[p].label}`)), h("button.btn.ghost", { onclick: run(() => api("/api/connections/mock", { method: "POST" })) },
          "+ Tài khoản giả lập (thử)"))),
      ...data.items.map((c) => connectionCard(c)),
      orphan.length ? h("div.card.stack", { style: "margin-top:16px" }, h("h3", {}, "Kênh không có kết nối"),
        h("p.muted", { style: "margin:0" }, "Kênh thử tạo tay, hoặc kênh mà kết nối đã bị xoá (kết nối lại để đăng được)."),
        channelTable(orphan)) : "",
      h("h3", {}, "Ứng dụng nền tảng (làm một lần)"),
      h("div.grid", { style: "grid-template-columns:repeat(auto-fit,minmax(320px,1fr))" },
        ...["facebook", "youtube", "tiktok"].map((p) => appCard(p, data.apps[p]))),
    );
  };
  const run = (fn) => async () => { try { await fn(); await draw(); } catch (e) { toast(e.message, "error"); } };

  async function connect(platform) {
    try {
      const { url } = await api(`/api/connections/${platform}/start`, { method: "POST" });
      const win = window.open(url, "omnicast-oauth", "width=620,height=760");
      if (!win) location.href = url;          // trình duyệt chặn cửa sổ bật lên
      const timer = setInterval(() => { if (!win || win.closed) { clearInterval(timer); draw(); } }, 1000);
    } catch (e) { toast(e.message, "error"); }
  }

  function appCard(platform, a) {
    const inputs = {};
    return h("div.card.stack", {},
      h("div.row", { style: "justify-content:space-between" }, h("h3", {}, a.label),
        h("span.badge", {}, a.configured ? "đã cấu hình" : "chưa cấu hình")),
      h("ol.muted", { style: "margin:0;padding-left:18px;font-size:13px" }, ...HELP[platform].map((t) => h("li", {}, t))),
      ...a.fields.map((f) => {
        if (f === "audited") {          // TikTok: chưa audit → chỉ được đăng thẳng ở chế độ Chỉ mình tôi
          inputs[f] = h("select", {}, new Option("Chưa (chỉ đăng thẳng được ở Chỉ mình tôi)", ""), new Option("Đã được audit", "1"));
          inputs[f].value = a.public[f] ? "1" : "";
          return h("label.field", {}, "App đã được TikTok audit?", inputs[f]);
        }
        return h("label.field", {}, FIELD_LABEL[f] || f, inputs[f] = h("input", {
          type: f.endsWith("secret") ? "password" : "text", autocomplete: "off", value: a.public[f] || "",
          placeholder: f.endsWith("secret") ? (a.configured ? "Đã lưu — để trống để giữ nguyên" : "") : "" }));
      }),
      h("label.field", {}, "Redirect URI (khai báo trong app)", h("div.row", {},
        h("code", { style: "word-break:break-all;flex:1" }, a.redirect_uri),
        h("button.btn.ghost.small", { onclick: () => copy(a.redirect_uri, "Redirect URI") }, "Sao chép"))),
      h("div.row", {}, h("button.btn", { onclick: run(async () => {
        const body = { [platform]: Object.fromEntries(Object.entries(inputs).map(([k, el]) => [k, el.value])) };
        await api("/api/connections/apps", { method: "PUT", body }); toast("Đã lưu app " + a.label);
      }) }, "Lưu")));
  }

  function connectionCard(c) {
    return h("div.card.stack", { style: "margin-top:16px" },
      h("div.row", { style: "justify-content:space-between" },
        h("div", {}, h("b", {}, `${c.label} · ${c.account_name}`), " ",
          h("span.badge", { style: c.status === "ok" ? "" : "color:var(--danger);border-color:var(--danger)" },
            c.status === "ok" ? "hoạt động" : "lỗi")),
        h("div.row", {},
          h("button.btn.ghost.small", { onclick: run(async () => { await api(`/api/connections/${c.id}/refresh`, { method: "POST" }); toast("Đã làm mới"); }) }, "Làm mới danh sách kênh"),
          h("button.btn.ghost.small", { onclick: () => connect(c.platform) }, "Kết nối lại"),
          h("button.btn.danger.small", { onclick: run(async () => {
            if (!confirm(`Xoá kết nối ${c.account_name}? Kênh vẫn giữ (để giữ lịch sử) nhưng không đăng được tới khi kết nối lại.`)) return;
            await api(`/api/connections/${c.id}`, { method: "DELETE" });
          }) }, "Xoá"))),
      c.note ? h("div", { style: "color:var(--danger)" }, "⚠️ " + c.note) : "",
      c.channels.length ? channelTable(c.channels) : h("p.muted", {}, "Không có kênh nào."));
  }

  function channelTable(list) {
    return h("div.stack", {}, ...list.map((ch) => {
      const s = ch.settings || {};
      const brand = h("select", {}, new Option("— chưa gán —", ""), ...ctx.brands.map((b) => new Option(b.name, b.id)));
      brand.value = ch.brand_id ?? "";
      const times = h("input", { value: (s.post_times || ["08:00", "12:00", "19:30"]).join(", "), style: "width:170px",
        title: "Giờ đăng mặc định, cách nhau dấu phẩy" });
      const extra = [];
      let privacy, mode, format;
      if (ch.platform === "youtube_channel") {
        privacy = h("select", {}, new Option("Riêng tư", "private"), new Option("Không công khai", "unlisted"), new Option("Công khai", "public"));
        privacy.value = s.youtube_privacy || "private";
        extra.push(h("label.field", {}, "Quyền riêng tư mặc định", privacy));
        format = h("select", { title: "Video dọc ≤ 3 phút lên YouTube thành Shorts; chọn ngang để đăng bản 16:9 (nếu đã có)" },
          new Option("Dọc 9:16 (Shorts)", "vertical"), new Option("Ngang 16:9", "landscape"));
        format.value = s.video_format || "vertical";
        extra.push(h("label.field", {}, "Khung video", format));
      }
      if (ch.platform === "tiktok_account") {
        mode = h("select", {}, new Option("Hộp nháp (tự động được)", "inbox"), new Option("Đăng thẳng (xác nhận từng bài)", "direct"));
        mode.value = s.tiktok_mode || "inbox";
        extra.push(h("label.field", {}, "Chế độ", mode));
      }
      return h("div.row.channel-row", {},
        h("div", { style: "min-width:180px;flex:1" }, h("span.badge", {}, PLATFORM_NAME[ch.platform] || ch.platform), " ", h("b", {}, ch.name),
          ch.handle ? h("span.muted", {}, " " + ch.handle) : ""),
        h("label.field", {}, "Thương hiệu", brand), h("label.field", {}, "Giờ đăng mặc định", times), ...extra,
        h("button.btn.small", { style: "align-self:flex-end", onclick: run(async () => {
          const settings = { post_times: times.value.split(",").map((t) => t.trim()).filter(Boolean) };
          if (privacy) settings.youtube_privacy = privacy.value;
          if (format) settings.video_format = format.value;
          if (mode) settings.tiktok_mode = mode.value;
          await api(`/api/channels/${ch.id}`, { method: "PATCH", body: { brand_id: brand.value ? Number(brand.value) : null, settings } });
          toast("Đã lưu kênh " + ch.name);
        }) }, "Lưu"));
    }));
  }

  window.addEventListener("message", (e) => { if (e.data?.type === "oauth" && document.body.contains(root)) draw(); });
  await draw();
}
