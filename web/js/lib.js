// Tiện ích dùng chung: gọi API, tạo phần tử, thông báo.

export async function api(path, { method = "GET", body } = {}) {
  const res = await fetch(path, {
    method,
    headers: body === undefined ? {} : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || `Lỗi ${res.status}`);
  return data;
}

// h("div.card", {onclick}, "chữ", child) — chữ luôn qua textContent, không chèn HTML thô
export function h(tag, attrs = {}, ...children) {
  const [name, ...classes] = tag.split(".");
  const el = document.createElement(name || "div");
  if (classes.length) el.className = classes.join(" ");
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === undefined || v === null || v === false) continue;
    if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else if (k in el && k !== "list") el[k] = v;
    else el.setAttribute(k, v);
  }
  for (const c of children.flat()) {
    if (c === null || c === undefined || c === false) continue;
    el.append(c instanceof Node ? c : document.createTextNode(String(c)));
  }
  return el;
}

export function toast(message, kind = "info") {
  const el = h("div.toast" + (kind === "error" ? ".error" : ""), {}, message);
  document.getElementById("toasts").append(el);
  setTimeout(() => el.remove(), 4000);
}

// Chờ việc nền xong (hỏi /api/jobs/{id} mỗi giây). onProgress(job) để cập nhật dòng trạng thái.
export async function waitJob(job, onProgress = () => {}) {
  while (job.status === "queued" || job.status === "running") {
    onProgress(job);
    await new Promise((r) => setTimeout(r, 1000));
    job = await api(`/api/jobs/${job.id}`);
  }
  if (job.status === "failed") throw new Error(job.error || "Việc nền bị lỗi");
  return job;
}

// Chọn thương hiệu cho trang cần đúng 1 thương hiệu: dùng bộ chọn trên cùng, hoặc hiện ô chọn tại chỗ.
export function pickBrand(ctx, root, onPick) {
  if (ctx.brandId) return ctx.brands.find((b) => b.id === ctx.brandId);
  if (!ctx.brands.length) {
    root.append(h("div.card.empty", {}, "Chưa có thương hiệu nào. ", h("a", { href: "#/brands" }, "Tạo thương hiệu trước.")));
    return null;
  }
  const sel = h("select", {}, new Option("— chọn thương hiệu —", ""), ...ctx.brands.map((b) => new Option(b.name, b.id)));
  sel.addEventListener("change", () => {
    if (!sel.value) return;
    localStorage.setItem("omni.brand", sel.value);
    document.getElementById("brand-select").value = sel.value;
    onPick();
  });
  root.append(h("div.card", {}, h("label.field", {}, "Trang này làm việc với một thương hiệu", sel)));
  return null;
}

// Ô chọn AI (trống = mặc định của thương hiệu / hệ thống). Trả về { el, value() }.
export async function aiPicker(label = "AI dùng cho việc này") {
  const st = await api("/api/ai");
  const prov = h("select", {}, new Option("Mặc định", ""),
    ...Object.entries(st.providers).map(([id, p]) => new Option(p.name + (p.ready ? "" : " (chưa sẵn sàng)"), id)));
  const model = h("input", { placeholder: "model (trống = mặc định)", style: "max-width:200px" });
  return {
    el: h("label.field", {}, label, h("div.row", {}, prov, model)),
    value: () => ({ provider: prov.value || null, model: model.value.trim() || null }),
  };
}

export function fmtTime(iso) {
  return iso ? new Date(iso).toLocaleString("vi-VN", { dateStyle: "short", timeStyle: "short" }) : "";
}

// ISO có múi giờ của máy (server bắt buộc giờ hẹn có múi giờ): 2027-01-02T08:00:00+07:00
export function isoLocal(d) {
  const off = -d.getTimezoneOffset(), sign = off >= 0 ? "+" : "-", pad = (n) => String(Math.floor(Math.abs(n))).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}:00` +
    `${sign}${pad(off / 60)}:${pad(off % 60)}`;
}
// <input type="datetime-local"> ⇄ ISO
export const toInput = (iso) => (iso ? isoLocal(new Date(iso)).slice(0, 16) : "");
export const fromInput = (v) => (v ? isoLocal(new Date(v)) : null);

export const PLATFORM_NAME = { facebook_page: "Facebook", youtube_channel: "YouTube", tiktok_account: "TikTok", mock: "Thử" };
export const POST_STATUS = { draft: "Nháp", pending_review: "Chờ duyệt", scheduled: "Đã lên lịch", publishing: "Đang đăng",
  published: "Đã đăng", failed: "Lỗi" };

export async function copy(text, label = "") {
  try { await navigator.clipboard.writeText(text); toast("Đã sao chép " + label); }
  catch { prompt("Sao chép thủ công:", text); }
}
