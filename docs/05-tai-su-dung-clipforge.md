# 05 — Tận dụng code từ ClipForge

ClipForge nằm ở `../Tool_TTS` (repo `is-buiquocdoanh/Tool_TTS`). Đã chạy thật ổn định: TTS VieNeu, lồng tiếng, dựng video,
đăng Facebook/TikTok/YouTube, hàng đợi, lập lịch 24/7. **Chép rồi sửa**, không viết lại từ đầu; **không sửa** repo ClipForge.

## Quy tắc khi chép một module

1. Chép file sang đúng vị trí trong bảng dưới. Đổi import `from studio...` → `from omnicast...`.
2. Đổi biến môi trường `VIENEU_DATA_DIR/PRIVATE_DIR/OUTPUT_DIR` → `OMNICAST_*` (đã có trong `omnicast/config.py`).
3. Tìm chỗ đọc **cài đặt toàn cục** (`automation.json`, `config()` một Page, một tài khoản TikTok, một kênh YouTube)
   → đổi thành tham số `brand` / `channel` truyền vào.
4. Chép kèm test tương ứng trong `../Tool_TTS/tests/`, sửa cho chạy với cấu trúc mới.
5. Ghi vào Nhật ký: chép từ commit ClipForge nào (`git -C ../Tool_TTS log -1 --format=%h`).

## Bảng ánh xạ

| ClipForge (`studio/…`) | OmniCast (`omnicast/…`) | Giai đoạn | Mức sửa | Ghi chú |
|---|---|---|---|---|
| `config.py` | `config.py` | 0 | ✅ đã làm | Viết mới, cùng ý tưởng |
| `storage/db.py` | `storage/db.py` | 0 | ✅ đã làm | Giữ cơ chế migration `PRAGMA user_version`, bảng mới |
| `storage/secrets.py` | `storage/secrets.py` | 1 | ✅ đã làm | File `secrets.json`; thêm `get/put`; token sẽ lưu theo `connection:<id>` |
| `security.py` | `security.py` | 0/6 | Nhỏ | Bản đầu chỉ localhost + kiểm Origin; chép phần `--lan` ở GĐ6 |
| `jobs.py` | `jobs.py` | 4 | Vừa | ClipForge giữ job trong RAM → OmniCast lưu bảng `jobs` |
| `ai/providers.py` | `ai/providers.py` | 1 | ✅ đã làm (545be41) | Chép nguyên; chỉ viết lại `_mock` (nhận dạng ý tưởng/biến thể/bài viết, nhắc tên thương hiệu) |
| `content/research.py` | `content/research.py` | 4 | Vừa | Nguồn lấy từ `brand.profile.research`; `seen_sources` thêm `brand_id` |
| `content/article.py` | `content/article.py` + `content/prompts.py` | 1 | ✅ đã làm | Chưa có viết từ nguồn tin (GĐ4) |
| `content/topics.py`, `topic_ideas.py`, `idea_bank.py` | `content/ideas.py` | 1 | ✅ đã làm | So khớp chép từ topics.py; gợi ý chưa dùng nghiên cứu nguồn (GĐ4) |
| `content/video_plan.py` ✅ | `content/video_plan.py` | 3 | Vừa | Prompt có `brand_context`, chống lặp theo brand |
| `content/skills.py` ✅ | `content/skills.py` | 3 | Nhỏ | Chép nguyên |
| `content/lessons.py`, `lesson_links.py` | (để sau) | — | — | Đặc thù website khoá học Atlas — chỉ chép nếu thương hiệu cần |
| `media/tts.py`, `dub.py`, `render.py`, `produce.py` ✅ | `media/` | 3 | Nhỏ | tts/dub chép nguyên (+`MockTTS`); render thêm `Theme` brand + slideshow; produce viết lại theo brand |
| `media/bgm.py`, `cover_art.py`, `cover_runner.py` ✅ | `media/` | 3 | Nhỏ | Nhạc nền lấy từ tài sản brand. **Không chép file nhạc ES_ (bản quyền)** |
| `media/skill_video.py`, `skill_3d.py`, `skill_agent.py`, `skill_runner.py`, `skill_style.py`, `parts3d.py` ✅ | `media/` | 3 | Nhỏ | Chép nguyên; `topics`/`settings` → `content/skill_ctx.py`. Chưa chép `skills/atlas-lesson-video` (đặc thù Atlas) |
| `media/lesson_video.py`, `sim_capture.py`, `kit_import.py` | (để sau) | — | — | Đặc thù Atlas |
| `social/publish.py` ✅ | `platforms/facebook.py`, `youtube.py`, `tiktok.py` | 2 | **Lớn** | Tách theo adapter; nhiều Page/kênh/tài khoản; giữ nguyên các chỗ đã sửa lỗi (xem dưới) |
| `social/notify.py` | `notify.py` | 4 | Nhỏ | Email caption TikTok |
| `publishing/queue.py`, `service.py` ✅ | `publishing/service.py` | 2 | Vừa | `queue` → bảng `posts` gắn `channel_id` |
| `automation/settings.py`, `pipelines.py`, `scheduler.py` | `automation/` | 4 | Vừa | `slots` toàn cục → `recipes` theo brand |
| `api/*.py` | `api/*.py` | dần | Vừa | |
| `web/css/base.css`, `app.css`, `js/lib.js` | `web/` | 0→ | Nhỏ | Bản khung đã có token màu đơn giản; có thể thay bằng base.css của ClipForge |
| `web/studio.html`, `css/studio.css`, `js/studio.js` ✅ | `web/` | 3 | Nhỏ | API `/api/…` → `/api/studio/…`; `videoparts.js` (video bài học) chưa cần |
| `translate/` | (không chép) | — | — | Tính năng dịch đang tắt ở ClipForge |
| `deploy/` | `deploy/` | 4 | Nhỏ | Đổi tên dịch vụ |

## Các lỗi ClipForge đã gặp — PHẢI giữ cách sửa khi chép

(Chi tiết: `../Tool_TTS/LICH_SU.md` mục 4 và Nhật ký.)

- **Meta:** callback OAuth là GET có `Referer: facebook.com` → không kiểm Origin/Referer cho GET.
- **Meta:** đọc trạng thái video theo `video_id` (không phải `post_id`); lỗi đọc trạng thái không được làm hỏng lần đăng.
- **Meta:** tiêu đề video dài lấy bằng `meta_title()` (dòng đầu, bỏ link/hashtag, ≤ 100 ký tự) — caption dài làm lỗi "Invalid parameter".
- **Meta:** app phải ở chế độ Live thì người khác mới thấy bài.
- **TikTok:** `total_chunk_count = floor(size/chunk)`, chunk cuối gánh phần dư. App chưa audit chỉ đăng được `SELF_ONLY`.
  Hộp nháp không nhận caption → ClipForge gửi caption qua email/QR (`segno`).
- **YouTube:** thumbnail tuỳ chỉnh cần kênh đã xác minh số điện thoại.
- **Windows:** tiến trình con cần `PYTHONIOENCODING=utf-8`, `PYTHONUTF8=1` (render.py in emoji → `UnicodeEncodeError`);
  ffmpeg `subtitles='C\:/path/sub.srt'`; file `.ps1` UTF-8 **có BOM**; `CREATE_NO_WINDOW` khi gọi CLI.
- **Claude Code CLI:** chạy trong thư mục trống (không nạp CLAUDE.md), bỏ `ANTHROPIC_API_KEY` khỏi env để tính vào gói Pro/Max.
- **Nhiều server:** khoá `data/scheduler.lock` để chỉ một server chạy lịch (tránh đăng trùng).
- **Lưu cấu hình:** đọc → sửa → nhớ ghi lại; ô key để trống = giữ key cũ.
- **Playwright:** Chromium ẩn cần `--window-size=1920,1080`.
