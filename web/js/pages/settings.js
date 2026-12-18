// Cài đặt AI: chọn AI mặc định, nhập key / đường dẫn CLI / model cho từng nhà cung cấp, gọi thử.
import { api, h, toast } from "../lib.js";

const HELP = {
  claude: "Trả tiền theo lượt gọi. Lấy key ở console.anthropic.com.",
  claude_code: "Dùng gói Claude Pro/Max đã đăng nhập trong Claude Code (lệnh claude). Không tốn API.",
  antigravity: "Dùng tài khoản Google đăng nhập trong extension Antigravity (lệnh agy).",
  openai: "OpenAI hoặc dịch vụ tương thích OpenAI (nhập base URL nếu không phải OpenAI).",
  ollama: "Chạy model trên máy, miễn phí. Cần mở ứng dụng Ollama. Model nhỏ hay viết sai JSON.",
  mock: "Không gọi AI — trả dữ liệu mẫu để thử quy trình.",
};

export async function render(root) {
  const st = await api("/api/ai");
  const fields = {};
  const def = h("select", {}, ...Object.entries(st.providers).map(([id, p]) => new Option(p.name, id)));
  def.value = st.default;

  const cards = Object.entries(st.providers).map(([id, p]) => {
    const f = (fields[id] = {});
    const rows = [];
    if (id === "claude" || id === "openai")
      rows.push(h("label.field", {}, "API key", f.api_key = h("input", { type: "password", autocomplete: "off",
        placeholder: p.ready ? "Đã lưu — để trống để giữ nguyên" : "Dán API key" })));
    if (id === "openai") rows.push(h("label.field", {}, "Base URL (tuỳ chọn)", f.base_url = h("input", { value: p.base_url || "" })));
    if (id === "ollama") rows.push(h("label.field", {}, "Địa chỉ Ollama", f.host = h("input", { value: p.host || "", placeholder: "http://127.0.0.1:11434" })));
    if (id === "claude_code" || id === "antigravity")
      rows.push(h("label.field", {}, `Đường dẫn CLI ${p.cli ? "(đã tìm thấy: " + p.cli + ")" : "(chưa tìm thấy)"}`,
        f.path = h("input", { placeholder: "Để trống = tự tìm" })));
    if (id !== "mock") {
      const list = "models-" + id;
      rows.push(h("label.field", {}, "Model", f.model = h("input", { value: p.model || "", list }),
        h("datalist", { id: list }, ...(p.models || []).map((m) => new Option(p.model_names?.[m] || m, m)))));
    }
    const out = h("div.muted");
    const test = h("button.btn.ghost.small", { type: "button", onclick: async () => {
      test.disabled = true; out.textContent = "Đang gọi thử…";
      try {
        const r = await api("/api/ai/test", { method: "POST", body: { provider: id, model: f.model?.value || null } });
        out.textContent = r.ok ? "✅ " + r.reply : "❌ " + r.error;
      } catch (e) { out.textContent = "❌ " + e.message; } finally { test.disabled = false; }
    } }, "Gọi thử");
    return h("div.card.stack", {},
      h("div.row", {}, h("h3", {}, p.name), h("span.badge", {}, p.ready ? "sẵn sàng" : "chưa cấu hình")),
      h("p.muted", { style: "margin:0" }, HELP[id] || ""), ...rows, h("div.row", {}, test), out);
  });

  const save = async () => {
    const body = { default: def.value };
    for (const [id, f] of Object.entries(fields)) {
      body[id] = {};
      for (const [k, el] of Object.entries(f)) if (el) body[id][k] = el.value;
    }
    try { await api("/api/ai", { method: "PUT", body }); toast("Đã lưu cài đặt AI"); root.replaceChildren(); await render(root); }
    catch (e) { toast(e.message, "error"); }
  };

  root.append(
    h("div.card.stack", {}, h("h3", {}, "AI mặc định"),
      h("p.muted", { style: "margin:0" }, "Dùng khi thương hiệu không chọn AI riêng. Key được lưu trong .local_private/ trên máy này, không bao giờ hiện lại."),
      h("div.row", {}, def, h("button.btn", { onclick: save }, "Lưu tất cả"))),
    h("div.grid", { style: "margin-top:16px;grid-template-columns:repeat(auto-fill,minmax(320px,1fr))" }, ...cards),
  );
}
