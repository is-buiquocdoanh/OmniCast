# 02 — Kiến trúc

## Nguyên tắc

1. **Cùng công nghệ với ClipForge** (Python 3.10, FastAPI, SQLite, JS thuần) để chép module sang được ngay — xem [ADR 0001](adr/0001-giu-stack-clipforge.md).
2. **Đa thương hiệu từ gốc**: mọi bảng nội dung có `brand_id`; cài đặt thuộc thương hiệu nằm trong bảng `brands`, không nằm trong file JSON toàn cục — xem [ADR 0002](adr/0002-mo-hinh-da-thuong-hieu.md).
3. **Adapter cho từng nền tảng**: phần còn lại của hệ thống chỉ biết giao diện `PlatformAdapter` — xem [ADR 0003](adr/0003-adapter-nen-tang.md).
4. **Engine cho từng kiểu nội dung**: viết bài, video skill, video 3D, slideshow… đều là "engine" có cùng giao diện `generate(brand, idea, options) -> ContentResult`.
5. **Việc nặng chạy nền** qua bảng `jobs` (không chặn request); GPU dùng chung một khoá.
6. **Chạy trên một máy** (máy cá nhân có GPU), một tiến trình. Không cần Redis/Postgres/Docker ở bản đầu.

## Sơ đồ module

```
server.py                      # wrapper → omnicast.main.run()
omnicast/
  config.py                    # MỌI đường dẫn + biến môi trường OMNICAST_*
  main.py                      # create_app(): gắn router, phục vụ web/, lifespan (scheduler, worker)
  security.py                  # chỉ localhost (sau: đăng nhập khi --lan); POST/PUT/DELETE kiểm Origin
  storage/
    db.py                      # SQLite + MIGRATIONS (PRAGMA user_version)
    secrets.py                 # .local_private/secrets.json: key AI, token OAuth theo connection_id
  brands/service.py            # CRUD thương hiệu + hồ sơ (profile JSON)
  platforms/
    base.py                    # PlatformAdapter, Auth, PostRequest/PostResult, registry, check_capability
    http.py                    # đọc JSON trả về + gợi ý lỗi tiếng Việt → PlatformError
    connections.py             # app credentials, OAuth start/finish (state 10 phút), lưu token theo connection
    mock.py                    # adapter giả cho test/demo — không gọi mạng
    facebook.py                # 1 lần đăng nhập → mọi Page; chữ/ảnh/Reels/video dài
    youtube.py                 # OAuth offline (refresh token), tải resumable, thumbnail, đếm quota/ngày
    tiktok.py                  # PKCE; hộp nháp (mặc định) | Direct Post có xác nhận
  jobs.py                      # việc nền trong bảng jobs (bản tối giản: 1 thread/việc; GĐ4 thay bằng worker + khoá GPU)
  ai/providers.py              # chép nguyên từ ClipForge: claude | claude_code | antigravity | openai | ollama | mock
  content/
    prompts.py                 # brand_context(brand), hashtags(), banned_found(), ai_choice() — dùng chung mọi engine
    store.py                   # bảng contents (biến thể nằm trong meta.variants)
    ideas.py                   # ngân hàng ý tưởng theo brand: so khớp chống trùng, AI gợi ý
    article.py                 # engine bài viết
    variants.py                # biến thể Facebook/YouTube/TikTok: AI hoặc cắt ghép; fit() ép giới hạn ký tự
    video_plan.py              # AI viết gói tiền kỳ video theo hồ sơ brand → workspace/projects/video_<id>/
    video.py                   # điều phối làm video: engine builtin | slideshow | skill → contents(kind=video); nhập video; bản 16:9
    skills.py                  # tìm skill dựng video (data/skills, ~/.claude/skills) — chép ClipForge
    skill_ctx.py               # ngữ cảnh thương hiệu cho engine skill (thay lịch sử chủ đề + cài đặt chung của ClipForge)
    research.py   (GĐ4)        # nghiên cứu nguồn
  media/
    tts.py, dub.py             # VieNeu (MockTTS khi OMNICAST_TTS=mock) + lồng tiếng theo phụ đề — chép ClipForge
    render.py                  # khung hình motion graphics/slideshow theo Theme của brand (màu, tên, logo, font) + thumbnail
    produce.py                 # dự án → MP4: giọng → hình → phụ đề → intro/outro → nhạc nền → ảnh bìa → bản 16:9
    edit.py                    # đổi tỉ lệ khung (blur/crop/pad), nối intro/outro
    bgm.py                     # nhạc nền theo hồ sơ brand (tài sản bgm)
    assets.py                  # tài sản brand: data/brands/<slug>/assets/<loại>/
    skill_video.py, skill_3d.py, skill_agent.py, skill_style.py, parts3d.py, cover_art.py, *_runner.py  # engine skill — chép ClipForge
  publishing/service.py        # posts: tạo từ biến thể, chuyển trạng thái, publish_now, run_due, recover_stuck
  media/probe.py               # ffprobe: thời lượng, khung dọc/ngang (chọn Reels hay video dài)
  automation/scheduler.py      # thread 30 s chạy run_due; khoá data/scheduler.lock (1 server)
  automation/   (GĐ4)          # recipes + worker jobs
  analytics/    (GĐ5)          # kéo số liệu từ nền tảng, tổng hợp
  files.py                     # đường dẫn ↔ URL (/out = output, /work = workspace), mã file tải lên
  api/                         # router mỏng theo nhóm: system, brands, channels, content, videos, studio, posts…
web/
  index.html, css/, js/app.js, js/lib.js, js/pages/*.js   # ứng dụng chính (hash router #/…)
  studio.html, js/studio.js, css/studio.css   # Studio lồng tiếng chép từ ClipForge (API /api/studio/…)
skills/                        # skill dựng video đi kèm (chép từ ClipForge khi cần)
tests/                         # conftest cô lập dữ liệu vào tmp_path
deploy/                        # chạy 24/7 (systemd, Task Scheduler)
```

`(GĐn)` = giai đoạn trong [lộ trình](04-lo-trinh.md) sẽ tạo module đó.

## Luồng chính

```
            ┌─────────── Công thức (recipe) của thương hiệu ───────────┐
            │  khung giờ  →  nguồn ý tưởng  →  engine  →  kênh đích      │
            └───────────────────────────────────────────────────────────┘
Scheduler ─► tạo job "generate" ─► Worker:
   1. Chọn ý tưởng (ngân hàng ý tưởng / nghiên cứu / AI gợi ý), tránh trùng lịch sử chủ đề của brand
   2. Engine tạo NỘI DUNG GỐC (video/ảnh/chữ) theo hồ sơ brand  → bảng contents
   3. Viết BIẾN THỂ cho từng kênh đích (caption, tiêu đề, hashtag, tỉ lệ khung) → bảng posts (draft/pending)
   4. Duyệt: brand.approval = auto → scheduled ; manual → chờ người duyệt trên giao diện
Scheduler mỗi 30 s ─► posts đến giờ ─► adapter(channel.platform).publish() ─► published | failed (+ thử lại)
Analytics mỗi vài giờ ─► adapter.fetch_metrics() ─► bảng metrics
```

## Giao diện (trang chính)

| Route | Trang | Giai đoạn |
|---|---|---|
| `#/` | Tổng quan: lỗi, việc chờ duyệt, lịch hôm nay, sức khoẻ kết nối | 0 (khung) → 4 |
| `#/brands` | Thương hiệu: danh sách, hồ sơ, kênh thuộc thương hiệu | 0–1 |
| `#/connections` | Kết nối nền tảng: OAuth, danh sách kênh lấy được, gán vào thương hiệu | 2 |
| `#/ideas` | Ngân hàng ý tưởng của thương hiệu: AI gợi ý, nhập tay, cảnh báo trùng | 1 ✅ |
| `#/create` | Tạo nội dung AI: tab Bài viết / Video (`?tab=video`), sửa + biến thể, xem video, bản 16:9, sửa lời thoại & dựng lại (`?idea=`, `?open=`) | 1 ✅, 3 ✅ |
| `#/settings` | Cài đặt AI: AI mặc định, key/CLI/model từng nhà cung cấp, gọi thử | 1 ✅ |
| `#/calendar` | Lịch nội dung tuần/tháng, kéo thả đổi giờ | 2 |
| `#/review` | Duyệt: nội dung + các biến thể theo kênh | 2 |
| `#/library` | Thư viện video (MP4 trong output/): xem, tạo nội dung để đăng | 3 ✅ |
| `#/studio` | Studio lồng tiếng (nhúng `studio.html?embed=1`, `?project=<id>`) | 3 ✅ |
| `#/automation` | Công thức tự động theo thương hiệu | 4 |
| `#/analytics` | Thống kê | 5 |
| `#/guide` | Hướng dẫn cài đặt, tạo app Meta/Google/TikTok | dần dần |

Thanh trên cùng có **bộ chọn thương hiệu** (Tất cả / từng thương hiệu) — mọi trang lọc theo lựa chọn này (lưu `localStorage`).

## Bảo mật

- Server mặc định chỉ nghe `127.0.0.1`. Chế độ `--lan` (sau) bắt đăng nhập mật khẩu như ClipForge.
- Token OAuth lưu theo `connection_id` trong `.local_private/secrets.json`; bảng `connections` chỉ lưu metadata (tên, hạn token, trạng thái).
- API không bao giờ trả về key/token; ô nhập key để trống = giữ key cũ.
