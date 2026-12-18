// Tổng quan: số liệu nhanh, tình trạng AI, lỗi gần đây, các bước bắt đầu.
import { api, fmtTime, h } from "../lib.js";

export async function render(root) {
  const d = await api("/api/dashboard");
  const stat = (label, value, hint, href) => h(href ? "a.card" : "div.card", { href, style: "color:inherit;text-decoration:none" },
    h("div.muted", {}, label), h("div.stat", {}, value), hint && h("div.muted", {}, hint));
  root.append(
    h("div.grid", {},
      stat("Thương hiệu đang hoạt động", d.brands, "", "#/brands"),
      stat("Kênh", d.channels, d.unassigned_channels ? `${d.unassigned_channels} kênh chưa gán thương hiệu` : ""),
      stat("Ý tưởng mới", d.ideas_new, "", "#/ideas"),
      stat("Nội dung đã tạo", d.contents, "", "#/create"),
      stat("AI mặc định", d.ai.ready ? "✅" : "⚠️", d.ai.name + (d.ai.ready ? "" : " — chưa cấu hình"), "#/settings"),
      stat("Chờ duyệt", d.posts.pending_review, "", "#/review?tab=pending_review"),
      stat("Lên lịch hôm nay", d.posts.today, `${d.posts.published_today} đã đăng hôm nay`, "#/calendar"),
      stat("Bài đăng lỗi", d.posts.failed, d.posts.failed ? "Xem và thử lại" : "", "#/review?tab=failed"),
      stat("Tự đăng bài", d.scheduler.active ? "✅" : "⏸",
        d.scheduler.active ? "Bộ lập lịch đang chạy (30 giây/lượt)" : d.scheduler.blocked ? "Server khác đang chạy lịch" : "Đang tắt (--no-scheduler)"),
      stat("Việc nền đang chạy", d.jobs_running),
    ),
    d.connections_error.length ? h("div.card", { style: "margin-top:16px;border-color:var(--danger)" }, h("h3", {}, "Kết nối cần xử lý"),
      h("ul", {}, d.connections_error.map((c) => h("li", {}, `${c.platform} · ${c.account_name}: `, h("span", { style: "color:var(--danger)" }, c.note || "lỗi"), " ",
        h("a", { href: "#/connections" }, "Kết nối lại"))))) : "",
    d.scheduler.last_error ? h("div.card", { style: "margin-top:16px;color:var(--danger)" }, "Bộ lập lịch lỗi: " + d.scheduler.last_error) : "",
    d.recent_failed_jobs.length ? h("div.card", { style: "margin-top:16px" }, h("h3", {}, "Lỗi gần đây"),
      h("ul", {}, d.recent_failed_jobs.map((j) => h("li", {}, `${fmtTime(j.finished_at)} · ${j.kind}: `, h("span", { style: "color:var(--danger)" }, j.error))))) : "",
    h("div.card", { style: "margin-top:16px" },
      h("h3", {}, "Bắt đầu"),
      h("ol", {},
        h("li", {}, "Chọn AI ở Cài đặt AI (Claude Code dùng gói Pro/Max sẵn có; Giả lập để thử)."),
        h("li", {}, "Tạo thương hiệu và điền hồ sơ: đối tượng, giọng văn, chủ đề, bài mẫu."),
        h("li", {}, "Vào Ý tưởng để AI gợi ý, rồi Tạo nội dung để viết bài + biến thể cho từng nền tảng."),
        h("li", {}, "Kết nối Facebook / YouTube / TikTok ở trang Kết nối, gán kênh vào thương hiệu."),
        h("li", {}, "Trong trình sửa nội dung bấm Tạo bài đăng → duyệt ở trang Duyệt → bộ lập lịch tự đăng đúng giờ."),
      ),
    ),
  );
}
