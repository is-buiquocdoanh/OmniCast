# 03 — Mô hình dữ liệu

CSDL: SQLite `data/omnicast.db`. Thời gian lưu chuỗi ISO 8601 **có múi giờ** (`2026-12-18T08:00:00+07:00`).
JSON lưu trong cột `TEXT` (tên cột kết thúc `_json`). Đổi cấu trúc = thêm migration mới (xem `omnicast/storage/db.py`).

> ✅ = đã có trong migration hiện tại · ⏳ = dự kiến (giai đoạn ghi bên cạnh)

## Quan hệ

```
brands 1──n channels n──1 connections
brands 1──n ideas
brands 1──n contents 1──n posts n──1 channels
posts 1──n post_attempts
brands 1──n recipes
channels 1──n metrics_daily
jobs (độc lập, tham chiếu qua ref_type/ref_id)
```

## Bảng

### `brands` ✅
| Cột | Kiểu | Ghi chú |
|---|---|---|
| id | INTEGER PK | |
| slug | TEXT UNIQUE | dùng làm tên thư mục `workspace/brands/<slug>/` |
| name | TEXT | |
| niche | TEXT | lĩnh vực, vd "Robotics & lập trình nhúng" |
| language | TEXT | mặc định `vi` |
| profile_json | TEXT | xem cấu trúc bên dưới |
| approval | TEXT | `manual` \| `auto` |
| active | INTEGER | 0/1 |
| created_at, updated_at | TEXT | |

`profile_json` (mọi khoá đều tuỳ chọn):
```jsonc
{
  "audience": "Sinh viên, kỹ sư trẻ",
  "tone": "Thân thiện, dễ hiểu, có ví dụ thực tế",
  "style_samples": ["bài mẫu 1", "bài mẫu 2"],
  "banned_words": ["..."],
  "default_hashtags": ["#robotics"],
  "topics": ["ROS 2", "AMR", "ESP32"],
  "voice": "Trúc Ly",                         // giọng VieNeu (preset hoặc giọng clone); trống = mặc định
  "video": {
    "engine": "builtin",                       // builtin | slideshow | skill
    "skill": "",                               // id skill khi engine = skill, vd "claude:robotics-tiktok-video"
    "duration": 45,                            // giây (15–180)
    "colors": {"bg1": "#091223", "bg2": "#103042", "accent": "#2bd4d1", "text": "#f6fafc"},
    "logo": "", "bgm": "", "intro": "", "outro": "", "font": "",   // tên file tài sản; trống = file đầu tiên của loại đó
    "bgm_enabled": true, "bgm_volume": 0.12,
    "landscape": false,                        // làm thêm bản 16:9 (YouTube)
    "reframe_mode": "blur",                    // blur | crop | pad
    "burn_subs": true, "max_speed": 1.4,       // in phụ đề; tốc độ đọc tối đa khi câu dài
    "cover_intro": true, "skill_themes": false // chỉ engine skill (ảnh bìa 1 giây đầu; theme màu của skill)
  },
  "research": {"rss": [], "github_keywords": [], "google_news": true},
  "ai": {"provider": "", "model": ""}
}
```

### `connections` ✅
Một lần đăng nhập OAuth. `platform` ∈ `facebook|youtube|tiktok|mock`. Cột: `id, platform, account_name, external_id,
status (ok|expired|error), expires_at, scopes, note, created_at, updated_at`. Token thật nằm trong `secrets.json` khoá `connection:<id>`.

### `channels` ✅
| Cột | Ghi chú |
|---|---|
| id | |
| brand_id | FK brands, **NULL được** (kênh lấy về chưa gán thương hiệu) |
| connection_id | FK connections, NULL được (kênh nhập tay/mock) |
| platform | `facebook_page` \| `youtube_channel` \| `tiktok_account` \| `mock` |
| external_id | Page ID / Channel ID / open_id — UNIQUE cùng platform |
| name, handle, avatar_url | |
| settings_json | giờ đăng mặc định, quyền riêng tư YouTube, chế độ TikTok (`inbox`), hashtag riêng… |
| active | |

### `ideas` ✅ (migration 2)
`id, brand_id, title, norm (chuẩn hoá để chống trùng, UNIQUE cùng brand_id), angle, hook, why, source (ai|research|manual|content), source_url, notes, status (new|used|discarded), used_content_id, created_at`.
Thay cho `video_topics` + `seen_sources` của ClipForge (chống lặp **theo từng thương hiệu**).

### `contents` ✅ (migration 2)
`id, brand_id, idea_id, kind (video|article|image|carousel), title, body (chữ gốc), media_path (tham chiếu "output:x.mp4"),
thumb_path, duration_s, aspect (9:16|16:9|1:1), engine, project_dir, status (generating|ready|failed|archived), error, meta_json, created_at, updated_at`.

`meta_json` của bài viết: `{"topic", "hashtags": [...], "ai": "provider/model", "extra", "warnings": [...],
"variants": {"facebook": {caption, hashtags, text}, "youtube": {title, description, hashtags, text}, "tiktok": {caption, hashtags, text}}}`
— `text` là chữ sẽ đăng (đã ép giới hạn ký tự của nền tảng). Giai đoạn 2 tạo `posts` từ các biến thể này.

Nội dung **video** (Giai đoạn 3): `body` = mô tả (gốc của caption), `media_path` = bản chính 9:16, `thumb_path` = ảnh bìa
(`<video>.thumb.jpg` cạnh video — adapter YouTube tự gắn), `project_dir` = thư mục dự án trong `workspace/projects/`
(engine builtin/slideshow: sửa lời thoại rồi dựng lại được). `meta_json` thêm: `{"script", "renditions": {"9:16": "output:a.mp4",
"16:9": "output:a_169.mp4"}, "voice", "bgm", "options" (engine, skill, duration…), "skill"}`.
Bài đăng chọn bản theo kênh: kênh có `settings.video_format = "landscape"` → bản 16:9 (nếu có), còn lại bản chính.
Tài sản thương hiệu (logo, ảnh, nhạc, intro/outro, font) là file ở `data/brands/<slug>/assets/<loại>/`, không có bảng.

### `posts` ✅ (migration 3)
Một nội dung đăng lên một kênh.
`id, content_id, channel_id, brand_id, kind (text|image|video), caption, title, media_path, link, options_json (privacy, made_for_kids…),
scheduled_at, status, external_post_id, external_url, result_note, error, attempts, origin (manual|automation), published_at, created_at, updated_at`.
Đăng xong: `scheduled_at = published_at = giờ đăng thật` (lịch hiện đúng ngày).

Vòng đời `status` (giống ClipForge; `publishing/service.py: TRANSITIONS`):
```
draft ─► pending_review ─► scheduled ─► publishing ─► published
   ▲            │  (bỏ duyệt)   │             └──► failed ─► (thử lại) scheduled
   └────────────┘◄──────────────┘
TikTok Direct: không có trạng thái riêng — API trả cờ `needs_confirm`; bộ lập lịch bỏ qua, người dùng bấm
"Xác nhận & đăng ngay" + chọn quyền riêng tư (không chọn sẵn) ─► publishing
Thương hiệu duyệt tự động (`auto`): bài mới vào thẳng `scheduled`; thủ công: `pending_review`.
```
Server khởi động: mục kẹt `publishing` → `failed` với lỗi "bị gián đoạn" (không tự đăng lại để tránh trùng).

### `post_attempts` ✅
Nhật ký từng lần đăng: `id, post_id, started_at, finished_at, ok, response_json, error`.

### `recipes` ⏳ GĐ4
`id, brand_id, name, enabled, kind (video|article), engine, options_json, idea_source (bank|research|ai|mixed),
slots_json ([{time:"08:00", days:[0..6]}]), target_channels_json ([channel_id…]), daily_limit, last_run_at`.

### `jobs` ✅
Việc nền: `id, kind, ref_type, ref_id, brand_id, status (queued|running|done|failed|cancelled), progress (0..1),
message, result_json, error, created_at, started_at, finished_at`.

### `metrics_daily` ⏳ GĐ5
`channel_id, day, followers, views, likes, comments, shares, watch_time_s` (PK `channel_id, day`) +
`post_metrics(post_id, fetched_at, views, likes, comments, shares)`.

### `settings` ✅
Khoá–giá trị cho cài đặt toàn ứng dụng (không thuộc thương hiệu nào): `key TEXT PK, value_json`.
