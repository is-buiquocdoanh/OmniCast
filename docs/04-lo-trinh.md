# 04 — Lộ trình

Quy tắc: làm theo thứ tự giai đoạn; trong một giai đoạn làm từ trên xuống. Mỗi ô `[ ]` là **một phiên làm việc nhỏ**
(code + test + cập nhật tài liệu). Xong thì đổi thành `[x]` và ghi Nhật ký trong `LICH_SU.md`.
Mỗi giai đoạn có **Tiêu chí xong** — chưa đạt thì chưa sang giai đoạn sau.

---

## Giai đoạn 0 — Khung dự án

- [x] Thư mục, tài liệu (README, AGENTS, LICH_SU, docs/01–08, ADR 0001–0003)
- [x] `pyproject.toml`, `.gitignore`, `.gitattributes`, `server.py`
- [x] `omnicast/config.py` (đường dẫn, biến `OMNICAST_*`), `omnicast/main.py` (FastAPI + phục vụ `web/`)
- [x] `storage/db.py` với migration 1: `settings, brands, connections, channels, jobs`
- [x] `brands/service.py` + `api/brands.py` (CRUD), `api/channels.py` (danh sách, thêm kênh mock, gán thương hiệu)
- [x] `platforms/base.py` (giao diện adapter + registry) + `platforms/mock.py`
- [x] Giao diện khung: thanh bên, bộ chọn thương hiệu, trang Tổng quan + Thương hiệu
- [x] Test: db, brands API, adapter mock
- [ ] `git init` + commit đầu + tạo repo GitHub (**người dùng quyết định** tên repo, công khai/riêng tư)

**Tiêu chí xong:** `server.py` chạy, tạo/sửa/xoá thương hiệu trên giao diện, pytest + ruff sạch.

---

## Giai đoạn 1 — AI & nội dung chữ theo thương hiệu

- [x] Chép `ai/providers.py` từ ClipForge (xem `05-tai-su-dung-clipforge.md`), `storage/secrets.py`; trang **Cài đặt AI**
- [x] Hồ sơ thương hiệu đầy đủ trên giao diện (đối tượng, giọng văn, bài mẫu, chủ đề, từ cấm, hashtag)
- [x] `content/prompts.py`: hàm `brand_context(brand) -> str` ghép hồ sơ thương hiệu vào prompt (dùng chung mọi engine)
- [x] Migration: `ideas`, `contents` (+ `jobs.py`: chạy việc nền tối giản, 1 thread/việc)
- [x] Ngân hàng ý tưởng: AI gợi ý N ý tưởng theo thương hiệu, nhập tay, chống trùng (chép logic `content/topics.py`)
- [x] Engine **bài viết** (`content/article.py` chép từ ClipForge, thêm `brand_context`)
- [x] Trang **Tạo nội dung** (bài viết) + danh sách nội dung theo thương hiệu
- [x] `content/variants.py`: từ nội dung gốc → caption/tiêu đề/hashtag riêng cho Facebook, YouTube, TikTok (giới hạn ký tự từng nền tảng)

**Tiêu chí xong:** 2 thương hiệu khác lĩnh vực tạo bài viết ra đúng giọng văn riêng; test bằng AI `mock`. ✅ Đạt 18/12/2026 (cả mock lẫn Claude Code thật).

---

## Giai đoạn 2 — Nhiều kênh & đăng bài

- [x] Migration: `posts`, `post_attempts`
- [x] `publishing/service.py`: tạo post, chuyển trạng thái (giống `publishing/queue.py` ClipForge), `run_due`, khôi phục mục kẹt
- [x] Adapter **Facebook**: OAuth 1 lần → lấy **tất cả Page** → tạo `channels`; đăng bài viết, ảnh, Reels, video dài
- [x] Adapter **YouTube**: OAuth nhiều lần (mỗi kênh/tài khoản Google một connection); tải video, thumbnail, quyền riêng tư
- [x] Adapter **TikTok**: OAuth nhiều tài khoản; hộp nháp (tự động) + Direct Post (`needs_confirm` — người dùng chọn quyền riêng tư + xác nhận từng bài)
- [x] Trang **Kết nối**: thêm kết nối, làm mới token, thấy kênh lấy được, gán kênh → thương hiệu
- [x] Trang **Duyệt**: nội dung + biến thể từng kênh, sửa caption, duyệt/bỏ duyệt, đăng ngay
- [x] Trang **Lịch**: tuần/tháng, lọc thương hiệu/kênh, kéo thả đổi giờ
- [x] Bộ lập lịch tối thiểu (thread 30 s, khoá `data/scheduler.lock` một server) chỉ chạy `run_due`
- [ ] Thử thật có kiểm soát: 1 bài viết lên 1 Page thử nghiệm (người dùng làm, AI không tự đăng)

**Tiêu chí xong:** 1 bài viết duyệt xong lên được 2 Page khác nhau với caption khác nhau; mọi test dùng mock httpx.

---

## Giai đoạn 3 — Video & Studio

- [x] Chép `media/` (tts, dub, render, produce, bgm, cover_art, skill_*); thêm extras `media`, `gpu` trong pyproject
  — skill tìm ở `data/skills` + `~/.claude/skills`; chưa chép `skills/atlas-lesson-video` (đặc thù Atlas)
- [x] Engine **video** (builtin + skill + 3D) nhận `brand` → giọng đọc, nhạc nền, mẫu từ hồ sơ thương hiệu
- [x] Studio lồng tiếng: chép `web/studio.html`, `css/studio.css`, `js/studio.js`, `api/studio.py`; nhúng `#/studio`
- [x] Thư viện tài sản theo thương hiệu: logo, ảnh, intro/outro, nhạc nền, font (`data/brands/<slug>/assets/`) + màu trong hồ sơ
- [x] Chuyển tỉ lệ khung: 1 video → 9:16 (Reels/Shorts/TikTok) và 16:9 (YouTube) khi cần (viền mờ / cắt giữa / viền đen)
  — crop **thông minh** theo chủ thể: chưa làm (để sau)
- [x] Engine **slideshow** (ảnh + giọng đọc + phụ đề) — không cần Claude Code, cho thương hiệu không có skill riêng
- [x] Dựng thử video thật cho 2 thương hiệu khác nhau

**Tiêu chí xong:** tạo video cho 2 thương hiệu khác lĩnh vực ✅ (18/12/2026: Bếp nhà Mai + Atlas Robotics, VieNeu + Claude Code thật),
đăng (thử) lên Reels + Shorts + TikTok hộp nháp — ⏳ người dùng tự thử khi đã kết nối tài khoản thật.

---

## Giai đoạn 4 — Tự động hoá 24/7

- [ ] Migration: `recipes`; trang **Tự động hoá** theo thương hiệu (khung giờ, engine, kênh đích, giới hạn/ngày)
- [ ] Worker `jobs` (hàng đợi việc nặng, khoá GPU, tiến độ, huỷ)
- [ ] Scheduler đầy đủ (chép `automation/scheduler.py`: 1 lần/khung/ngày, chạy bù ≤ 2 h, giới hạn/ngày) theo **recipe**
- [ ] Nghiên cứu nguồn theo thương hiệu (chép `content/research.py`, cấu hình RSS/từ khoá trong hồ sơ)
- [ ] Tổng quan: lỗi gần đây, việc chờ duyệt, lịch hôm nay, hạn token sắp hết
- [ ] Thông báo (email / Telegram) khi lỗi hoặc có bài chờ duyệt
- [ ] `deploy/`: systemd + Task Scheduler (chép từ ClipForge, đổi tên dịch vụ `omnicast`)

**Tiêu chí xong:** 2 thương hiệu tự chạy 7 ngày không cần can thiệp (ngoài duyệt), không đăng trùng.

---

## Giai đoạn 5 — Đo lường & tối ưu

- [ ] Migration `metrics_daily`, `post_metrics`; `adapter.fetch_metrics()` cho 3 nền tảng
- [ ] Trang **Thống kê**: biểu đồ theo kênh, bài tốt nhất, giờ đăng hiệu quả
- [ ] AI đọc số liệu → gợi ý chủ đề/giờ đăng cho thương hiệu
- [ ] Tái chế: video dài → clip ngắn (theo phụ đề), bài viết → slideshow

## Giai đoạn 6 — Mở rộng (P2)

- [ ] Hộp thư bình luận gom kênh + AI gợi ý trả lời (người duyệt mới gửi)
- [ ] Nhiều người dùng + phân quyền; `--lan` có đăng nhập
- [ ] Instagram / Threads / Zalo OA
