// Studio lồng tiếng (chép từ ClipForge): nhúng studio.html trong khung. ?project=<id> mở phụ đề của dự án video AI.
import { h } from "../lib.js";

export async function render(root, { query }) {
  const qs = new URLSearchParams({ embed: "1" });
  if (query.get("project")) qs.set("project", query.get("project"));
  root.classList.add("wide");
  root.append(
    h("div.row.muted", { style: "margin-bottom:8px;font-size:13px" },
      "Lồng tiếng video bằng giọng VieNeu: tải video + phụ đề (SRT/VTT) → sửa câu → nghe thử → xuất MP4. ",
      "Video xuất ra nằm ở ", h("a", { href: "#/library" }, "Thư viện"), " — từ đó tạo nội dung để đăng. ",
      h("a", { href: "/studio.html" + (query.get("project") ? "?project=" + encodeURIComponent(query.get("project")) : ""),
        target: "_blank" }, "Mở toàn màn hình ↗")),
    h("iframe.studio-frame", { src: "/studio.html?" + qs, title: "Studio lồng tiếng" }));
}
