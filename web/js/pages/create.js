// Tạo nội dung: AI viết bài theo hồ sơ thương hiệu (từ chủ đề hoặc ý tưởng), xem/sửa bài và biến thể từng nền tảng.
import { aiPicker, api, fmtTime, fromInput, h, pickBrand, PLATFORM_NAME, POST_STATUS, toast, waitJob } from "../lib.js";

const PLAT = { facebook: "Facebook", youtube: "YouTube", tiktok: "TikTok" };
const KIND = { article: "Bài viết", video: "🎬 Video", image: "Ảnh", carousel: "Album" };
const CSTATUS = { generating: "⏳ đang dựng", failed: "❌ lỗi", archived: "đã cất" };
const outUrl = (ref) => (ref && ref.startsWith("output:") ? "/out/" + encodeURIComponent(ref.slice(7)) : "");

export async function render(root, { ctx, query }) {
  const brand = pickBrand(ctx, root, () => location.reload());
  if (!brand) return;
  const ai = await aiPicker();
  const editor = h("div");
  const list = h("div.stack");

  // ── Form viết bài ──
  const ideas = (await api(`/api/brands/${brand.id}/ideas?status=new`)).items;
  const ideaSel = h("select", {}, new Option("— không dùng ý tưởng —", ""), ...ideas.map((i) => new Option(i.title, i.id)));
  const topic = h("input", { placeholder: "Chủ đề bài viết, vd: 5 mẹo dùng LiDAR cho robot trong nhà" });
  if (query.get("idea")) ideaSel.value = query.get("idea");
  const syncTopic = () => { topic.disabled = !!ideaSel.value; if (ideaSel.value) topic.value = ""; };
  ideaSel.addEventListener("change", syncTopic); syncTopic();
  const length = h("select", {}, new Option("Ngắn (60–120 chữ)", "short"), new Option("Vừa (150–250 chữ)", "medium"), new Option("Dài (300–500 chữ)", "long"));
  length.value = "medium";
  const extra = h("textarea", { placeholder: "Yêu cầu bổ sung (tuỳ chọn), vd: nhắc chương trình giảm giá cuối tuần" });
  const withVariants = h("input", { type: "checkbox", checked: true });
  const status = h("div.muted");
  const go = h("button.btn", { onclick: async () => {
    go.disabled = true;
    try {
      const { job } = await api("/api/contents/article", { method: "POST", body: {
        brand_id: brand.id, topic: topic.value, idea_id: ideaSel.value ? Number(ideaSel.value) : null,
        length: length.value, extra: extra.value, with_variants: withVariants.checked, ...ai.value() } });
      const done = await waitJob(job, (j) => { status.textContent = "⏳ " + (j.message || "Đang chờ…"); });
      status.textContent = "✅ Đã viết xong: " + done.result.title;
      if (ideaSel.value) ideaSel.selectedOptions[0].remove();
      ideaSel.value = ""; syncTopic(); topic.value = "";
      await drawList();
      await openEditor(done.result.content_id);
    } catch (e) { status.textContent = "❌ " + e.message; } finally { go.disabled = false; }
  } }, "✍️ Viết bài");

  // ── Danh sách nội dung ──
  async function drawList() {
    const items = (await api(`/api/contents?brand_id=${brand.id}`)).items;
    list.replaceChildren(...(items.length ? items.map((c) => h("div.card.row", { style: "justify-content:space-between" },
      h("div", {}, h("b", {}, c.title), h("div.muted", { style: "font-size:13px" },
        `${KIND[c.kind] || c.kind} · ${fmtTime(c.created_at)} · ${c.meta.ai || ""}`,
        c.status !== "ready" ? h("span.badge", { style: "margin-left:6px" }, CSTATUS[c.status] || c.status) : ""),
        c.status === "failed" && c.error ? h("div", { style: "color:var(--danger);font-size:13px" }, "❌ " + c.error) : "",
        (c.meta.warnings || []).length ? h("div", { style: "color:var(--danger);font-size:13px" }, "⚠️ " + c.meta.warnings.join("; ")) : ""),
      h("button.btn.ghost.small", { onclick: () => openEditor(c.id) }, "Mở")))
      : [h("div.empty", {}, "Chưa có nội dung nào.")]));
  }

  // ── Trình sửa bài + biến thể ──
  async function openEditor(id) {
    const c = await api(`/api/contents/${id}`);
    const title = h("input", { value: c.title });
    const body = h("textarea", { value: c.body, style: c.kind === "video" ? "min-height:90px" : "min-height:220px" });
    const v = c.meta.variants || {};
    const vf = {};
    const vcards = Object.keys(PLAT).filter((p) => v[p]).map((p) => {
      const x = v[p], f = (vf[p] = {});
      const tags = (f.hashtags = h("input", { value: (x.hashtags || []).join(" ") }));
      const rows = p === "youtube"
        ? [h("label.field", {}, "Tiêu đề (≤ 100 ký tự)", f.title = h("input", { value: x.title, maxLength: 100 })),
           h("label.field", {}, "Mô tả", f.description = h("textarea", { value: x.description.replace(/\n\n#\S+(?: #\S+)*$/, "") }))]
        : [h("label.field", {}, "Caption", f.caption = h("textarea", { value: x.caption, style: "min-height:120px" }))];
      return h("div.card.stack", {}, h("div.row", { style: "justify-content:space-between" }, h("b", {}, PLAT[p]),
        h("button.btn.ghost.small", { onclick: async () => {
          await navigator.clipboard.writeText(p === "youtube" ? `${x.title}\n\n${x.text}` : x.text); toast("Đã sao chép " + PLAT[p]);
        } }, "Sao chép")), ...rows, h("label.field", {}, "Hashtag", tags),
        h("div.muted", { style: "font-size:12px" }, `${(x.text || "").length} ký tự sẽ đăng`));
    });
    const act = (fn) => async () => { try { await fn(); await drawList(); } catch (e) { toast(e.message, "error"); } };
    const vStatus = h("div.muted");
    editor.replaceChildren(h("div.card.stack", { style: "margin-top:16px;border-color:var(--accent)" },
      h("div.row", { style: "justify-content:space-between" }, h("h3", {}, "Sửa nội dung"),
        h("button.btn.ghost.small", { onclick: () => editor.replaceChildren() }, "Đóng")),
      (c.meta.warnings || []).length ? h("div", { style: "color:var(--danger)" }, "⚠️ " + c.meta.warnings.join("; ")) : "",
      c.kind === "video" ? await videoBox(c) : "",
      h("label.field", {}, "Tiêu đề (để quản lý)", title),
      h("label.field", {}, c.kind === "video" ? "Mô tả video (gốc của caption)" : "Bài gốc", body),
      h("div.muted", {}, "Hashtag gốc: " + (c.meta.hashtags || []).join(" ")),
      h("h4", { style: "margin-bottom:0" }, "Biến thể theo nền tảng"),
      vcards.length ? h("div.grid", { style: "grid-template-columns:repeat(auto-fit,minmax(280px,1fr))" }, ...vcards)
        : h("p.muted", {}, "Chưa có biến thể."),
      h("div.row", {},
        h("button.btn", { onclick: act(async () => {
          const variants = {};
          for (const [p, f] of Object.entries(vf)) {
            variants[p] = { hashtags: f.hashtags.value.split(/\s+/).filter(Boolean) };
            if (p === "youtube") Object.assign(variants[p], { title: f.title.value, description: f.description.value });
            else variants[p].caption = f.caption.value;
          }
          await api(`/api/contents/${id}`, { method: "PATCH", body: { title: title.value, body: body.value, variants } });
          toast("Đã lưu"); await openEditor(id);
        }) }, "Lưu"),
        h("button.btn.ghost", { onclick: act(async () => {
          await api(`/api/contents/${id}`, { method: "PATCH", body: { title: title.value, body: body.value } });
          const { job } = await api(`/api/contents/${id}/variants`, { method: "POST", body: { use_ai: true, ...ai.value() } });
          await waitJob(job, (j) => { vStatus.textContent = "⏳ " + (j.message || ""); });
          vStatus.textContent = ""; await openEditor(id);
        }) }, "AI viết lại biến thể"),
        h("button.btn.ghost", { onclick: act(async () => {
          await api(`/api/contents/${id}`, { method: "PATCH", body: { title: title.value, body: body.value } });
          await api(`/api/contents/${id}/variants`, { method: "POST", body: { use_ai: false } });
          await openEditor(id);
        }) }, "Biến thể nhanh (không AI)"),
        h("button.btn.danger", { onclick: act(async () => {
          if (!confirm("Xoá nội dung này?")) return;
          await api(`/api/contents/${id}`, { method: "DELETE" }); editor.replaceChildren();
        }) }, "Xoá")),
      vStatus));
    if (c.status === "ready") editor.firstChild.append(await publishBox(c));
    editor.scrollIntoView({ behavior: "smooth" });
  }

  // ── Video: xem, bản 16:9, Studio, sửa lời thoại + dựng lại ──
  async function videoBox(c) {
    if (c.status === "generating") {
      const st = h("div.muted", {}, "⏳ Video đang dựng…");
      const jobs = (await api(`/api/jobs?brand_id=${c.brand_id}`)).items.filter((j) => j.ref_id === c.id && ["queued", "running"].includes(j.status));
      if (jobs[0]) waitJob(jobs[0], (j) => { st.textContent = `⏳ ${Math.round(j.progress * 100)}% · ${j.message}`; })
        .then(() => openEditor(c.id), (e) => { st.textContent = "❌ " + e.message; drawList(); });
      return h("div.card", {}, st);
    }
    if (c.status === "failed") return h("div.card", { style: "color:var(--danger)" }, "❌ Dựng video lỗi: " + c.error);
    const r = c.meta.renditions || {};
    const msg = h("div.muted");
    const act = (label, fn, cls = "btn.ghost.small") => h("button." + cls, { onclick: async (e) => {
      e.target.disabled = true;
      try { await fn(); } catch (err) { toast(err.message, "error"); } finally { e.target.disabled = false; }
    } }, label);
    const tools = [
      h("div.muted", { style: "font-size:13px" }, `${(c.duration_s || 0).toFixed(1)} giây · ${c.aspect || ""} · engine ${c.engine}` +
        (c.meta.voice ? ` · giọng ${c.meta.voice}` : "") + (c.meta.bgm ? ` · nhạc ${c.meta.bgm}` : "")),
      h("div.row", {}, ...Object.entries(r).map(([k, ref]) => h("a.badge", { href: outUrl(ref), target: "_blank" }, "Bản " + k)),
        c.thumb_path ? h("a.badge", { href: outUrl(c.thumb_path), target: "_blank" }, "Ảnh bìa") : ""),
      h("div.row", {},
        r["16:9"] ? "" : act("↔️ Tạo bản 16:9 (YouTube)", async () => {
          msg.textContent = "⏳ Đang đổi khung…"; await api(`/api/contents/${c.id}/renditions`, { method: "POST", body: { aspect: "16:9" } });
          await openEditor(c.id);
        }),
        c.project_dir && ["builtin", "slideshow"].includes(c.engine)
          ? h("a.btn.ghost.small", { href: `#/studio?project=${encodeURIComponent(c.project_dir)}` }, "🎙️ Mở phụ đề trong Studio") : "",
        c.project_dir && ["builtin", "slideshow"].includes(c.engine) ? act("✏️ Sửa lời thoại & dựng lại", () => cuesEditor(c, cueBox)) : ""),
      msg];
    const cueBox = h("div");
    return h("div.stack", {}, h("div.video-box", {},
      h("video", { src: outUrl(c.media_path), controls: true, preload: "metadata", poster: outUrl(c.thumb_path) || undefined }),
      h("div.stack", {}, ...tools)), cueBox);
  }

  async function cuesEditor(c, box) {
    const data = await api(`/api/contents/${c.id}/cues`);
    const rows = data.cues.map((q) => ({ q, t: h("textarea", { value: q.text, style: "min-height:44px" }) }));
    const st = h("div.muted");
    box.replaceChildren(h("div.card.stack", {}, h("b", {}, "Lời thoại (mỗi ô một câu phụ đề; giữ nguyên mốc thời gian)"),
      ...rows.map(({ q, t }) => h("label.field", {}, `${q.start.toFixed(1)}s → ${q.end.toFixed(1)}s`, t)),
      h("div.row", {}, h("button.btn", { onclick: async (e) => {
        e.target.disabled = true;
        try {
          await api(`/api/contents/${c.id}/cues`, { method: "PUT", body: { cues: rows.map(({ q, t }) => ({ ...q, text: t.value })) } });
          const { job } = await api(`/api/contents/${c.id}/rerender`, { method: "POST" });
          await waitJob(job, (j) => { st.textContent = `⏳ ${Math.round(j.progress * 100)}% · ${j.message}`; });
          toast("Đã dựng lại video"); await openEditor(c.id);
        } catch (err) { st.textContent = "❌ " + err.message; e.target.disabled = false; }
      } }, "Lưu & dựng lại"), st)));
  }

  // ── Đăng lên kênh: chọn kênh của thương hiệu → tạo bài đăng (chờ duyệt / tự duyệt) ──
  async function publishBox(c) {
    const [targets, existing] = await Promise.all([api(`/api/contents/${c.id}/targets`), api(`/api/posts?content_id=${c.id}`)]);
    const checks = targets.items.map((t) => ({ t, el: h("input", { type: "checkbox", checked: t.ok, disabled: !t.ok }) }));
    const mode = h("select", {}, new Option("Khung giờ mặc định kế tiếp của từng kênh", "slot"), new Option("Chọn giờ", "pick"));
    const when = h("input", { type: "datetime-local", style: "display:none" });
    mode.addEventListener("change", () => { when.style.display = mode.value === "pick" ? "" : "none"; });
    const go = h("button.btn", { onclick: async () => {
      const ids = checks.filter((x) => x.el.checked).map((x) => x.t.id);
      if (mode.value === "pick" && !when.value) return toast("Hãy chọn giờ đăng", "error");
      try {
        const r = await api(`/api/contents/${c.id}/posts`, { method: "POST", body: {
          channel_ids: ids, scheduled_at: mode.value === "pick" ? fromInput(when.value) : null } });
        const st = r.items[0]?.status;
        toast(`Đã tạo ${r.items.length} bài đăng — ` + (st === "scheduled" ? "đã lên lịch (tự duyệt)" : "đang chờ duyệt"));
        await openEditor(c.id);
      } catch (e) { toast(e.message, "error"); }
    } }, "📤 Tạo bài đăng");
    return h("div.stack", { style: "border-top:1px solid var(--line);padding-top:12px" },
      h("h4", {}, "Đăng lên kênh"),
      targets.items.length ? h("div.stack", {}, ...checks.map(({ t, el }) => h("label.row", {}, el,
        h("span.badge", {}, PLATFORM_NAME[t.platform] || t.platform), t.name,
        t.ok ? h("span.muted", { style: "font-size:12px" }, "· khung kế tiếp " + fmtTime(t.next_slot))
          : h("span.muted", { style: "font-size:12px" }, "· " + t.reason))))
        : h("p.muted", {}, "Thương hiệu chưa có kênh. ", h("a", { href: "#/connections" }, "Kết nối tài khoản"), " rồi gán kênh vào thương hiệu."),
      targets.items.some((t) => t.ok) ? h("div.row", {}, mode, when, go) : "",
      existing.items.length ? h("div", {}, h("div.muted", {}, "Bài đăng của nội dung này:"),
        h("ul", {}, ...existing.items.map((p) => h("li", {}, `${PLATFORM_NAME[p.platform] || ""} · ${p.channel_name} · ${fmtTime(p.scheduled_at)} · `,
          h("a", { href: `#/review?post=${p.id}` }, POST_STATUS[p.status]))))) : "");
  }

  // ── Form làm video ──
  const vf = await videoForm();
  const articleCard = h("div.card.stack", {},
      h("h3", {}, `Viết bài cho ${brand.name}`),
      h("div.grid", { style: "grid-template-columns:repeat(auto-fit,minmax(260px,1fr))" },
        h("label.field", {}, `Từ ý tưởng (${ideas.length} ý tưởng mới)`, ideaSel), h("label.field", {}, "…hoặc chủ đề", topic)),
      h("div.grid", { style: "grid-template-columns:repeat(auto-fit,minmax(260px,1fr))" }, h("label.field", {}, "Độ dài", length), ai.el),
      extra,
      h("label.row", {}, withVariants, "Viết luôn biến thể cho từng nền tảng (Facebook / YouTube / TikTok)"),
      h("div.row", {}, go), status);
  const tabs = { article: articleCard, video: vf };
  const tabBar = h("div.row", { style: "margin-bottom:12px" }, ...Object.entries({ article: "✍️ Bài viết", video: "🎬 Video" })
    .map(([k, label]) => h("button.btn" + (k === (query.get("tab") || "article") ? "" : ".ghost"), { "data-tab": k, onclick: () => show(k) }, label)));
  function show(k) {
    for (const [name, el] of Object.entries(tabs)) el.style.display = name === k ? "" : "none";
    for (const b of tabBar.children) b.className = "btn" + (b.dataset.tab === k ? "" : " ghost");
  }
  root.append(tabBar, articleCard, vf,
    editor,
    h("h3", {}, "Nội dung đã tạo"), list,
  );
  show(query.get("tab") || "article");
  await drawList();
  if (query.get("open")) await openEditor(Number(query.get("open")));

  async function videoForm() {
    const opts = await api("/api/videos/options");
    const pv = brand.profile.video || {};
    const vIdea = h("select", {}, new Option("— không dùng ý tưởng —", ""), ...ideas.map((i) => new Option(i.title, i.id)));
    const vTopic = h("input", { placeholder: "Chủ đề video, vd: 3 lỗi khi kho cá" });
    vIdea.addEventListener("change", () => { vTopic.disabled = !!vIdea.value; if (vIdea.value) vTopic.value = ""; });
    const engine = h("select", {}, ...opts.engines.map((e) => new Option(e.name, e.id)));
    engine.value = pv.engine || "builtin";
    const skill = h("select", {}, new Option(opts.skills.length ? "— chọn skill —" : "(không tìm thấy skill dựng video trên máy)", ""),
      ...opts.skills.map((x) => new Option(`${x.name} (${x.engine === "build3d" ? "3D" : "render"})`, x.id)));
    skill.value = pv.skill || "";
    const skillField = h("label.field", {}, "Skill dựng video", skill);
    const syncEngine = () => { skillField.style.display = engine.value === "skill" ? "" : "none"; };
    engine.addEventListener("change", syncEngine); syncEngine();
    const duration = h("input", { type: "number", min: 15, max: 180, value: pv.duration || 45, style: "max-width:110px" });
    const voice = h("select", {}, new Option(brand.profile.voice ? `Theo thương hiệu: ${brand.profile.voice}` : "Theo thương hiệu (mặc định VieNeu)", ""));
    let voicesLoaded = false;
    voice.addEventListener("focus", async () => {         // nạp danh sách giọng khi cần (lần đầu nạp mô hình VieNeu ~ vài giây)
      if (voicesLoaded) return; voicesLoaded = true;
      try { for (const v of (await api("/api/studio/voices")).voices) voice.append(new Option(v.label, v.id)); }
      catch (e) { toast("Không tải được danh sách giọng: " + e.message, "error"); }
    });
    const wide = h("input", { type: "checkbox", checked: !!pv.landscape });
    const music = h("input", { type: "checkbox", checked: pv.bgm_enabled !== false });
    const vExtra = h("textarea", { placeholder: "Yêu cầu bổ sung (tuỳ chọn), vd: nhấn mạnh mẹo giữ cá không tanh" });
    const bar = h("progress", { max: 1, value: 0, style: "display:none" });
    const vStatus = h("div.muted");
    const vAi = await aiPicker();
    const goV = h("button.btn", { onclick: async () => {
      goV.disabled = true; bar.style.display = ""; bar.value = 0;
      try {
        const r = await api("/api/videos", { method: "POST", body: {
          brand_id: brand.id, topic: vTopic.value, idea_id: vIdea.value ? Number(vIdea.value) : null, engine: engine.value,
          skill: skill.value || null, duration: Number(duration.value), voice: voice.value || null, landscape: wide.checked,
          bgm: music.checked, extra: vExtra.value, ...vAi.value() } });
        await drawList();
        const done = await waitJob(r.job, (j) => { bar.value = j.progress; vStatus.textContent = "⏳ " + (j.message || "Đang chờ…"); });
        vStatus.textContent = "✅ Video xong: " + done.result.title;
        if (vIdea.value) vIdea.selectedOptions[0].remove();
        vIdea.value = ""; vTopic.disabled = false; vTopic.value = "";
        await drawList(); await openEditor(done.result.content_id);
      } catch (e) { vStatus.textContent = "❌ " + e.message; await drawList(); }
      finally { goV.disabled = false; bar.style.display = "none"; }
    } }, "🎬 Làm video");
    return h("div.card.stack", {},
      h("h3", {}, `Làm video cho ${brand.name}`),
      h("div.grid", { style: "grid-template-columns:repeat(auto-fit,minmax(260px,1fr))" },
        h("label.field", {}, `Từ ý tưởng (${ideas.length} ý tưởng mới)`, vIdea), h("label.field", {}, "…hoặc chủ đề", vTopic)),
      h("div.grid", { style: "grid-template-columns:repeat(auto-fit,minmax(220px,1fr))" },
        h("label.field", {}, "Kiểu video", engine), skillField, h("label.field", {}, "Thời lượng (giây)", duration),
        h("label.field", {}, "Giọng đọc", voice)),
      h("div.row", {}, h("label.row", {}, music, "Nhạc nền"), h("label.row", {}, wide, "Làm thêm bản ngang 16:9 (YouTube)"),
        h("a", { href: "#/brands", style: "font-size:13px" }, "Màu, logo, nhạc, intro/outro: Thương hiệu → Video")),
      vAi.el, vExtra,
      h("div.row", {}, goV, h("span.muted", { style: "font-size:13px" }, "AI viết kịch bản → giọng VieNeu đọc → dựng hình → nhạc nền → caption từng nền tảng")),
      bar, vStatus);
  }
}
