// Thương hiệu & kênh: tạo/sửa/xoá thương hiệu, thêm kênh thử, gán kênh vào thương hiệu.
import { api, h, toast } from "../lib.js";

const PLATFORM = { facebook_page: "Facebook", youtube_channel: "YouTube", tiktok_account: "TikTok", mock: "Thử" };

export async function render(root, { ctx }) {
  const ai = await api("/api/ai");
  const draw = async () => {
    await ctx.reloadBrands();
    const channels = (await api("/api/channels")).items;
    root.replaceChildren(createForm(), ...brandCards(channels), unassignedCard(channels));
  };

  const run = (fn) => async (e) => {
    e?.preventDefault?.();
    try { await fn(e); await draw(); } catch (err) { toast(err.message, "error"); }
  };

  function createForm() {
    const name = h("input", { placeholder: "Vd: Atlas Robotics", required: true });
    const niche = h("input", { placeholder: "Vd: Robotics & lập trình nhúng" });
    return h("form.card.stack", { onsubmit: run(async () => {
      await api("/api/brands", { method: "POST", body: { name: name.value, niche: niche.value } });
      toast("Đã tạo thương hiệu");
    }) },
      h("h3", {}, "Thêm thương hiệu"),
      h("div.row", {}, h("label.field", {}, "Tên", name), h("label.field", { style: "flex:1" }, "Lĩnh vực", niche),
        h("button.btn", { type: "submit", style: "align-self:flex-end" }, "Tạo")),
    );
  }

  function brandCards(channels) {
    if (!ctx.brands.length) return [h("div.card.empty", { style: "margin-top:16px" }, "Chưa có thương hiệu nào.")];
    // Bộ chọn thương hiệu ở thanh trên: chỉ hiện thương hiệu đang chọn
    const shown = ctx.brandId ? ctx.brands.filter((b) => b.id === ctx.brandId) : ctx.brands;
    return shown.map((b) => {
      const mine = channels.filter((c) => c.brand_id === b.id);
      const p = b.profile || {};
      const lines = (v) => (Array.isArray(v) ? v.join("\n") : v || "");
      const f = {
        name: h("input", { value: b.name }),
        niche: h("input", { value: b.niche || "", placeholder: "Vd: Robotics & lập trình nhúng" }),
        language: h("select", {}, new Option("Tiếng Việt", "vi"), new Option("Tiếng Anh", "en")),
        audience: h("textarea", { value: p.audience || "", placeholder: "Ai xem kênh này? Tuổi, nghề, nhu cầu…" }),
        tone: h("textarea", { value: p.tone || "", placeholder: "Vd: Thân thiện, dễ hiểu, có ví dụ thực tế, xưng 'mình'" }),
        topics: h("textarea", { value: lines(p.topics), placeholder: "Mỗi dòng một chủ đề chính" }),
        cta: h("input", { value: p.cta || "", placeholder: "Vd: Theo dõi page để nhận mẹo mỗi ngày" }),
        hashtags: h("input", { value: lines(p.default_hashtags).replace(/\n/g, " "), placeholder: "#robotics #atlas" }),
        banned: h("textarea", { value: lines(p.banned_words), placeholder: "Mỗi dòng một từ/cụm từ cấm" }),
        notes: h("textarea", { value: p.style_notes || "", placeholder: "Ghi chú văn phong: độ dài, emoji, cách mở bài…" }),
        samples: h("textarea", { value: (p.style_samples || []).join("\n---\n"), style: "min-height:140px",
          placeholder: "Dán 2–4 bài mẫu của page, ngăn nhau bằng một dòng ---" }),
        approval: h("select", {}, new Option("Duyệt tay (an toàn)", "manual"), new Option("Tự duyệt", "auto")),
        aiProv: h("select", {}, new Option("Theo AI mặc định", ""),
          ...Object.entries(ai.providers).map(([id, x]) => new Option(x.name, id))),
        aiModel: h("input", { value: p.ai?.model || "", placeholder: "model (trống = mặc định)" }),
      };
      f.language.value = b.language || "vi";
      f.approval.value = b.approval;
      f.aiProv.value = p.ai?.provider || "";
      const mockName = h("input", { placeholder: "Tên kênh thử" });
      const field = (label, el, hint) => h("label.field", {}, label, el, hint && h("span.muted", { style: "font-size:12px" }, hint));
      const split = (t) => t.split("\n").map((s) => s.trim()).filter(Boolean);
      return h("details.card", { style: "margin-top:16px", open: shown.length === 1 },
        h("summary", {}, h("b", {}, b.name), " ", h("span.muted", {}, b.niche || "chưa ghi lĩnh vực"), " ",
          h("span.badge", {}, `${mine.length} kênh`), " ", h("span.badge", {}, b.approval === "auto" ? "tự duyệt" : "duyệt tay")),
        h("div.stack", { style: "margin-top:12px" },
          h("div.grid", {}, field("Tên", f.name), field("Lĩnh vực", f.niche), field("Ngôn ngữ viết", f.language)),
          h("div.grid", {}, field("Đối tượng", f.audience), field("Giọng văn", f.tone), field("Chủ đề chính", f.topics)),
          h("div.grid", {}, field("Lời kêu gọi hành động", f.cta), field("Hashtag thương hiệu", f.hashtags, "Luôn được gắn vào bài"),
            field("Từ cấm", f.banned, "Bài có từ cấm sẽ bị cảnh báo khi duyệt")),
          field("Văn phong mẫu", f.notes),
          field("Bài mẫu", f.samples, "AI bắt chước giọng văn, cách trình bày — không chép nội dung"),
          h("div.grid", {}, field("Chế độ duyệt", f.approval), field("AI riêng cho thương hiệu", h("div.row", {}, f.aiProv, f.aiModel))),
          h("div.row", {},
            h("button.btn", { onclick: run(async () => {
              await api(`/api/brands/${b.id}`, { method: "PATCH", body: {
                name: f.name.value, niche: f.niche.value, language: f.language.value, approval: f.approval.value,
                profile: {
                  audience: f.audience.value.trim(), tone: f.tone.value.trim(), topics: split(f.topics.value),
                  cta: f.cta.value.trim(), default_hashtags: f.hashtags.value.trim(), banned_words: split(f.banned.value),
                  style_notes: f.notes.value.trim(),
                  style_samples: f.samples.value.split(/\n-{3,}\n/).map((s) => s.trim()).filter(Boolean),
                  ai: { provider: f.aiProv.value, model: f.aiModel.value.trim() },
                } } });
              toast("Đã lưu hồ sơ");
            }) }, "Lưu hồ sơ"),
            h("a.btn.ghost", { href: "#/ideas", onclick: () => localStorage.setItem("omni.brand", b.id) }, "Ý tưởng"),
            h("a.btn.ghost", { href: "#/create", onclick: () => localStorage.setItem("omni.brand", b.id) }, "Viết bài"),
            h("a.btn.ghost", { href: "#/create?tab=video", onclick: () => localStorage.setItem("omni.brand", b.id) }, "Làm video"),
            h("button.btn.danger", { onclick: run(async () => {
              if (!confirm(`Xoá thương hiệu "${b.name}"? Ý tưởng và nội dung của nó bị xoá theo; kênh thành "chưa gán".`)) throw new Error("Đã huỷ");
              await api(`/api/brands/${b.id}`, { method: "DELETE" });
            }) }, "Xoá"),
          ),
          videoSection(b),
          h("h4", { style: "margin-bottom:0" }, "Kênh"),
          mine.length ? h("ul", {}, mine.map((c) => h("li", {}, `[${PLATFORM[c.platform] || c.platform}] ${c.name} `,
            h("button.btn.ghost.small", { onclick: run(() => api(`/api/channels/${c.id}`, { method: "PATCH", body: { brand_id: null } })) }, "Bỏ gán"))))
            : h("p.muted", {}, "Chưa có kênh. Kết nối nền tảng thật ở Giai đoạn 2; giờ có thể thêm kênh thử:"),
          h("div.row", {}, mockName, h("button.btn.ghost", { onclick: run(async () => {
            await api("/api/channels/mock", { method: "POST", body: { name: mockName.value, brand_id: b.id } });
          }) }, "+ Kênh thử")),
        ),
      );
    });
  }

  // ── Video & giọng đọc: cài đặt dựng video + tài sản (logo, ảnh, nhạc, intro/outro, font) ──
  function videoSection(b) {
    const v = b.profile.video || {};
    const c = v.colors || {};
    const opt = (pairs, val) => { const s = h("select", {}, ...pairs.map(([id, t]) => new Option(t, id))); s.value = val; return s; };
    const color = (val, dflt) => h("input.swatch", { type: "color", value: /^#[0-9a-f]{6}$/i.test(val || "") ? val : dflt });
    const f = {
      voice: h("input", { value: b.profile.voice || "", placeholder: "Trống = giọng mặc định VieNeu", list: `voices-${b.id}` }),
      engine: opt([["builtin", "Motion graphics"], ["slideshow", "Slideshow ảnh"], ["skill", "Skill Claude"]], v.engine || "builtin"),
      skill: h("input", { value: v.skill || "", placeholder: "Tên skill (khi dùng Skill Claude)" }),
      duration: h("input", { type: "number", min: 15, max: 180, value: v.duration || 45 }),
      bg1: color(c.bg1, "#091223"), bg2: color(c.bg2, "#103042"), accent: color(c.accent, "#2bd4d1"), text: color(c.text, "#f6fafc"),
      bgmOn: h("input", { type: "checkbox", checked: v.bgm_enabled !== false }),
      bgmVol: h("input", { type: "range", min: 0, max: 0.5, step: 0.01, value: v.bgm_volume ?? 0.12 }),
      landscape: h("input", { type: "checkbox", checked: !!v.landscape }),
      subs: h("input", { type: "checkbox", checked: v.burn_subs !== false }),
      cover: h("input", { type: "checkbox", checked: v.cover_intro !== false }),
      maxSpeed: h("input", { type: "number", min: 1, max: 2, step: 0.05, value: v.max_speed || 1.4 }),
      bgm: h("select", {}, new Option("File nhạc đầu tiên", "")), logo: h("select", {}, new Option("Logo đầu tiên", "")),
    };
    const voices = h("datalist", { id: `voices-${b.id}` });
    const assetList = h("div.row");
    const kind = opt([["logo", "Logo"], ["image", "Ảnh (slideshow)"], ["bgm", "Nhạc nền"], ["intro", "Intro"], ["outro", "Outro"], ["font", "Font"]], "logo");
    const file = h("input", { type: "file" });
    async function loadAssets() {
      const items = (await api(`/api/brands/${b.id}/assets`)).items;
      for (const [sel, k, cur] of [[f.bgm, "bgm", v.bgm], [f.logo, "logo", v.logo]]) {
        sel.replaceChildren(sel.options[0], ...items.filter((a) => a.kind === k).map((a) => new Option(a.name, a.name)));
        sel.value = cur || "";
      }
      assetList.replaceChildren(...(items.length ? items.map((a) => h("div.asset", {},
        ["logo", "image"].includes(a.kind) ? h("img", { src: a.url, alt: a.name }) : h("span.badge", {}, a.kind),
        h("a", { href: a.url, target: "_blank" }, a.name),
        h("button.btn.ghost.small", { title: "Xoá", onclick: async () => {
          if (!confirm(`Xoá ${a.name}?`)) return;
          try { await api(a.url, { method: "DELETE" }); await loadAssets(); } catch (e) { toast(e.message, "error"); }
        } }, "✕"))) : [h("span.muted", {}, "Chưa có tài sản. Không có nhạc nền thì video không có nhạc.")]));
    }
    const box = h("details.card", { style: "background:var(--bg)", ontoggle: async (e) => {
      if (!e.target.open || box.dataset.loaded) return;
      box.dataset.loaded = "1";
      await loadAssets().catch((err) => toast(err.message, "error"));
      api("/api/studio/voices").then((r) => voices.replaceChildren(...r.voices.map((x) => new Option(x.label, x.id)))).catch(() => {});
    } },
      h("summary", {}, h("b", {}, "🎬 Video & giọng đọc")),
      h("div.stack", { style: "margin-top:10px" },
        h("div.grid", {}, h("label.field", {}, "Giọng đọc VieNeu", f.voice, voices), h("label.field", {}, "Kiểu video mặc định", f.engine),
          h("label.field", {}, "Skill (nếu dùng)", f.skill), h("label.field", {}, "Thời lượng mặc định (giây)", f.duration)),
        h("div.row", {}, h("span.muted", {}, "Màu:"), h("label.row", {}, f.bg1, "nền trên"), h("label.row", {}, f.bg2, "nền dưới"),
          h("label.row", {}, f.accent, "nhấn"), h("label.row", {}, f.text, "chữ")),
        h("div.grid", {}, h("label.field", {}, "Logo trên video", f.logo), h("label.field", {}, "Nhạc nền", f.bgm),
          h("label.field", {}, "Âm lượng nhạc", f.bgmVol), h("label.field", {}, "Tốc độ đọc tối đa", f.maxSpeed)),
        h("div.row", {}, h("label.row", {}, f.bgmOn, "Ghép nhạc nền"), h("label.row", {}, f.subs, "In phụ đề"),
          h("label.row", {}, f.landscape, "Làm thêm bản 16:9"), h("label.row", {}, f.cover, "Ảnh bìa đầu video (skill)")),
        h("button.btn", { style: "align-self:flex-start", onclick: run(async () => {
          await api(`/api/brands/${b.id}`, { method: "PATCH", body: { profile: { voice: f.voice.value.trim(), video: {
            engine: f.engine.value, skill: f.skill.value.trim(), duration: Number(f.duration.value) || 45,
            colors: { bg1: f.bg1.value, bg2: f.bg2.value, accent: f.accent.value, text: f.text.value },
            bgm_enabled: f.bgmOn.checked, bgm: f.bgm.value, bgm_volume: Number(f.bgmVol.value), logo: f.logo.value,
            landscape: f.landscape.checked, burn_subs: f.subs.checked, cover_intro: f.cover.checked,
            max_speed: Number(f.maxSpeed.value) || 1.4 } } } });
          toast("Đã lưu cài đặt video");
        }) }, "Lưu cài đặt video"),
        h("h4", {}, "Tài sản"), assetList,
        h("div.row", {}, kind, file, h("button.btn.ghost", { onclick: async () => {
          if (!file.files[0]) return toast("Chọn file trước", "error");
          const fd = new FormData(); fd.append("kind", kind.value); fd.append("file", file.files[0]);
          const r = await fetch(`/api/brands/${b.id}/assets`, { method: "POST", body: fd });
          const d = await r.json().catch(() => ({}));
          if (!r.ok) return toast(d.detail || "Tải lên lỗi", "error");
          file.value = ""; toast("Đã thêm " + d.name); await loadAssets();
        } }, "Tải lên"))));
    return box;
  }

  function unassignedCard(channels) {
    const free = channels.filter((c) => c.brand_id === null);
    if (!free.length) return "";
    return h("div.card", { style: "margin-top:16px" }, h("h3", {}, "Kênh chưa gán thương hiệu"),
      h("ul", {}, free.map((c) => {
        const sel = h("select", {}, new Option("— chọn —", ""), ...ctx.brands.map((b) => new Option(b.name, b.id)));
        return h("li.row", {}, `[${PLATFORM[c.platform] || c.platform}] ${c.name}`, sel,
          h("button.btn.small", { onclick: run(async () => {
            if (!sel.value) throw new Error("Chọn thương hiệu trước");
            await api(`/api/channels/${c.id}`, { method: "PATCH", body: { brand_id: Number(sel.value) } });
          }) }, "Gán"));
      })));
  }

  await draw();
}
