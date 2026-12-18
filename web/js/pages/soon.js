// Trang chưa làm: nói rõ thuộc giai đoạn nào để người dùng/AI biết tra lộ trình.
import { h } from "../lib.js";

export async function render(root, { route }) {
  root.append(h("div.card.empty", {},
    h("h3", {}, route.title),
    h("p", {}, `Trang này thuộc Giai đoạn ${route.phase} trong lộ trình (docs/04-lo-trinh.md).`),
  ));
}
