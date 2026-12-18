// Ứng dụng chính: router theo hash (#/…), thanh bên, bộ chọn thương hiệu dùng chung mọi trang.
import { api, toast } from "./lib.js";

// phase: giai đoạn lộ trình sẽ làm trang này (docs/04-lo-trinh.md); null = đã có
const ROUTES = [
  { path: "", title: "Tổng quan", module: "dashboard", phase: null },
  { path: "brands", title: "Thương hiệu & kênh", module: "brands", phase: null },
  { path: "ideas", title: "Ý tưởng", module: "ideas", phase: null },
  { path: "create", title: "Tạo nội dung", module: "create", phase: null },
  { path: "connections", title: "Kết nối", module: "connections", phase: null },
  { path: "review", title: "Duyệt", module: "review", phase: null },
  { path: "calendar", title: "Lịch đăng", module: "calendar", phase: null },
  { path: "library", title: "Thư viện video", module: "library", phase: null },
  { path: "studio", title: "Studio lồng tiếng", module: "studio", phase: null },
  { path: "automation", title: "Tự động hoá", module: "soon", phase: 4 },
  { path: "analytics", title: "Thống kê", module: "soon", phase: 5 },
  { path: "settings", title: "Cài đặt AI", module: "settings", phase: null },
];

const ctx = {
  brands: [],
  get brandId() { const v = localStorage.getItem("omni.brand"); return v ? Number(v) : null; },
  async reloadBrands() {
    ctx.brands = (await api("/api/brands")).items;
    fillBrandSelect();
  },
};

function fillBrandSelect() {
  const sel = document.getElementById("brand-select");
  sel.replaceChildren(new Option("Tất cả thương hiệu", ""));
  for (const b of ctx.brands) sel.append(new Option(b.name, b.id));
  if (!ctx.brands.some((b) => b.id === ctx.brandId)) localStorage.removeItem("omni.brand");
  sel.value = ctx.brandId ?? "";
}

function renderNav(current) {
  const nav = document.getElementById("nav");
  nav.replaceChildren(...ROUTES.map((r) => {
    const a = document.createElement("a");
    a.href = "#/" + r.path;
    a.textContent = r.title;
    if (r.phase) { const s = document.createElement("span"); s.className = "soon"; s.textContent = "GĐ" + r.phase; a.append(s); }
    if (r === current) a.classList.add("active");
    return a;
  }));
}

async function route() {
  const [rawPath, qs = ""] = location.hash.replace(/^#\/?/, "").split("?");
  const path = rawPath.split("/")[0];
  const query = new URLSearchParams(qs);
  const current = ROUTES.find((r) => r.path === path) || ROUTES[0];
  renderNav(current);
  document.getElementById("page-title").textContent = current.title;
  document.getElementById("brand-select").value = ctx.brandId ?? "";
  // Thay #view bằng phần tử mới để sự kiện của trang cũ không chồng lên trang mới
  const old = document.getElementById("view");
  const view = document.createElement("main");
  view.id = "view";
  old.replaceWith(view);
  try {
    const page = await import(`./pages/${current.module}.js`);
    await page.render(view, { route: current, query, ctx });
  } catch (err) {
    view.textContent = "Lỗi tải trang: " + err.message;
    toast(err.message, "error");
  }
}

document.getElementById("brand-select").addEventListener("change", (e) => {
  if (e.target.value) localStorage.setItem("omni.brand", e.target.value);
  else localStorage.removeItem("omni.brand");
  route();
});
document.getElementById("theme-toggle").addEventListener("click", () => {
  const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
  document.documentElement.dataset.theme = next;
  localStorage.setItem("omni.theme", next);   // lưu chuỗi thô (không JSON) — bài học từ ClipForge
});
window.addEventListener("hashchange", route);

ctx.reloadBrands().catch((e) => toast(e.message, "error")).finally(route);
