# 06 — Nền tảng mạng xã hội

> Số liệu hạn mức / quyền có thể thay đổi. Trước khi code một adapter, **mở tài liệu chính thức kiểm tra lại**
> và ghi ngày kiểm tra vào Nhật ký. Cách làm đã chạy thật ở ClipForge: `../Tool_TTS/studio/social/publish.py`.

## Giao diện adapter (tóm tắt — mã nguồn: `omnicast/platforms/base.py`)

```python
class PlatformAdapter(Protocol):
    platform: str                    # loại kênh: "facebook_page" | "youtube_channel" | "tiktok_account" | "mock"
    connection_platform: str         # loại kết nối: "facebook" | "youtube" | "tiktok" | "mock"
    capabilities: set[str]           # ⊂ {"text", "image", "video"}
    app_fields: list[str]            # trường thông tin app người dùng nhập ở trang Kết nối
    def oauth_url(self, app, state, redirect_uri) -> tuple[str, dict]          # (url, extra — vd PKCE verifier)
    def oauth_callback(self, app, code, redirect_uri, extra) -> ConnectionResult  # token + các kênh lấy được
    def refresh_channels(self, auth: Auth) -> list[dict]
    def publish(self, channel: dict, req: PostRequest, auth: Auth) -> PostResult
    def fetch_metrics(self, channel, since, auth) -> list[dict]               # GĐ5
```
`Auth(app, secret, save)` = thông tin app + token của **một** kết nối (nhiều tài khoản cùng nền tảng = nhiều kết nối).
Redirect URI phải đăng ký trong app của từng nền tảng: `http://localhost:7870/api/oauth/{facebook|youtube|tiktok}/callback`
(trang Kết nối hiện đúng URI kèm nút chép).

Mọi lỗi từ nền tảng → `PlatformError(message_vi, code, raw)`: thông điệp tiếng Việt cho người dùng, giữ mã lỗi gốc để tra.

## Facebook (Meta Graph API)

- **Một đăng nhập → nhiều Page**: gọi `GET /me/accounts` lấy danh sách Page + **Page access token** từng Page → mỗi Page một `channel`.
  Token Page lấy từ user token dài hạn thì không hết hạn (trừ khi đổi mật khẩu / gỡ quyền) → vẫn phải xử lý `expired`.
- Quyền thường cần: `pages_show_list`, `pages_manage_posts`, `pages_read_engagement`, `publish_video`, `read_insights` (thống kê),
  `business_management` (Page thuộc Business Manager). Quyền nâng cao cần **App Review**; app phải **Live** để người khác thấy bài.
- Đăng: bài chữ/link `POST /{page_id}/feed`; ảnh `/{page_id}/photos`; Reels `/{page_id}/video_reels` (khởi tạo → tải → hoàn tất);
  video dài `/{page_id}/videos`. Trạng thái video đọc theo `video_id`.
- Thống kê: Page Insights / video insights (cần `read_insights`).

## YouTube (Data API v3 + Analytics API)

- Mỗi tài khoản Google = một `connection`; một tài khoản có thể có nhiều kênh (Brand Account) → khi OAuth người dùng **chọn kênh** trên màn hình Google;
  muốn nhiều kênh thì kết nối nhiều lần.
- Scope: `youtube.upload`, `youtube.readonly`; thống kê: `yt-analytics.readonly`.
- **Hạn mức:** mặc định 10.000 đơn vị/ngày **cho cả dự án Google Cloud** (dùng chung mọi kênh!). `videos.insert` tốn khoảng 1.600 đơn vị
  → chỉ ~6 video/ngày cho tất cả kênh. Có thể xin tăng hạn mức (form audit của Google). Scheduler phải **đếm hạn mức** và dời bài khi sắp hết.
- Dự án API chưa qua kiểm định: video tải lên có thể **bị khoá ở chế độ riêng tư** → đặt mặc định `private`, ghi rõ trên giao diện.
- Shorts: video dọc ≤ 3 phút; không có API riêng, chỉ cần tỉ lệ dọc (+ `#Shorts` trong tiêu đề/mô tả là tuỳ chọn).
- Thumbnail tuỳ chỉnh: `thumbnails.set`, kênh phải xác minh số điện thoại.

## TikTok (Content Posting API + Display API)

- Mỗi tài khoản TikTok = một `connection` + một `channel` (định danh `open_id`).
- Scope: `user.info.basic`, `video.upload` (hộp nháp), `video.publish` (Direct Post), `user.info.stats` + `video.list` (thống kê).
- **Hộp nháp (inbox)** — `/v2/post/publish/inbox/video/init/`: được dùng cho tự động hoá. Người dùng mở app TikTok để hoàn tất đăng.
  Hộp nháp không nhận caption → gửi caption cho người dùng (email/QR, như ClipForge).
- **Direct Post** — bắt buộc theo quy định TikTok:
  - Gọi `creator_info/query` trước, hiển thị tên/ảnh tài khoản, các quyền riêng tư được phép.
  - **Không chọn sẵn** quyền riêng tư; người dùng tự chọn và **bấm xác nhận từng bài** → bài có cờ `needs_confirm` (tính từ kênh, không phải trạng thái riêng); bộ lập lịch bỏ qua các bài này.
  - App chưa audit: chỉ `SELF_ONLY`, tài khoản đích phải để riêng tư.
- Upload theo chunk: `total_chunk_count = floor(size/chunk)`, chunk cuối gánh phần dư.
- Trang pháp lý (Terms/Privacy) cần URL công khai — ClipForge dùng repo `too_tts_legal` (GitHub Pages); OmniCast cần trang riêng nếu tạo app TikTok mới.

## Giới hạn caption (dùng trong `content/variants.py`)

| Nền tảng | Tiêu đề | Caption / mô tả | Hashtag |
|---|---|---|---|
| Facebook bài viết | — | rất dài (giữ < ~2.000 ký tự cho dễ đọc) | 3–5 |
| Facebook video dài | ≤ 100 ký tự (dùng `meta_title`) | mô tả | 3–5 |
| YouTube | ≤ 100 ký tự | ≤ 5.000 byte, không dùng `<` `>` | ≤ 15 (nên 3–5) |
| TikTok | — | ≤ 2.200 ký tự | 3–6 |

## Thử nghiệm an toàn

- Test tự động: **luôn** mock `httpx` hoặc dùng `platforms/mock.py`. Không có test nào được gọi API thật.
- Thử thật: người dùng tự bấm trên giao diện, dùng Page/kênh **thử nghiệm**, YouTube `private`, TikTok hộp nháp.
