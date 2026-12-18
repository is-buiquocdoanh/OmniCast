# Lịch sử & bàn giao — OmniCast

> Đọc file này trước khi làm bất cứ việc gì (sau `AGENTS.md`).
> **Hết mỗi phiên:** thêm mục vào [Nhật ký](#5-nhật-ký), cập nhật [Trạng thái](#1-trạng-thái-hiện-tại) và [Việc tiếp theo](#2-việc-tiếp-theo).
> Người dùng giao tiếp bằng **tiếng Việt**; code comment, giao diện cũng bằng tiếng Việt.
> Dự án gốc: ClipForge ở `../Tool_TTS` (lịch sử của nó: `../Tool_TTS/LICH_SU.md`).

## 1. Trạng thái hiện tại

*Cập nhật: 18/12/2026 — Xong Giai đoạn 3 (Video & Studio): dựng thật 3 video + 1 video skill bằng VieNeu + Claude Code. Chưa đăng thật lên nền tảng nào (chờ người dùng kết nối). Git: `main` → `git@github-doanh:is-buiquocdoanh/OmniCast.git`.*

| Phần | Trạng thái |
|---|---|
| Tài liệu: README, AGENTS (+ CLAUDE/GEMINI/Copilot trỏ về), docs 01–08, ADR 0001–0003 | ✅ |
| Server FastAPI `server.py` (cổng 7870), giao diện `web/` | ✅ |
| CSDL SQLite: migration 1 (`settings, brands, connections, channels, jobs`) + 2 (`ideas, contents`) + 3 (`posts, post_attempts`) | ✅ |
| Thương hiệu: hồ sơ đầy đủ (đối tượng, giọng văn, chủ đề, lời kêu gọi, hashtag, từ cấm, văn phong + bài mẫu, AI riêng, chế độ duyệt) | ✅ |
| **Kết nối** (`#/connections`): nhập app Facebook/YouTube/TikTok, OAuth popup, nhiều tài khoản/nền tảng, làm mới, xoá; kênh: gán thương hiệu, khung giờ đăng, quyền riêng tư YouTube, chế độ TikTok | ✅ Test mock; chưa OAuth thật |
| Adapter **Facebook** (mọi Page, chữ/ảnh/Reels/video dài), **YouTube** (resumable, thumbnail, quota), **TikTok** (PKCE, hộp nháp / Direct Post có xác nhận) | ✅ Test bằng `FakeNet` |
| **Bài đăng** (`publishing/service.py`): tạo từ biến thể, khung giờ kế tiếp, duyệt, đăng ngay, thử lại, khôi phục mục kẹt | ✅ |
| Trang **Duyệt** (`#/review`) + **Lịch** tuần (`#/calendar`, kéo thả đổi ngày); hộp tạo bài đăng trong Tạo nội dung | ✅ |
| Bộ lập lịch 30 s (`automation/scheduler.py`, khoá `data/scheduler.lock`) | ✅ Đã thấy tự đăng đúng giờ (mock) |
| **AI**: 6 nhà cung cấp chép từ ClipForge (Claude API, Claude Code, Antigravity, OpenAI, Ollama, giả lập); trang **Cài đặt AI** | ✅ Claude Code thật đã chạy được |
| **Ý tưởng** (`#/ideas`): AI gợi ý theo hồ sơ thương hiệu, nhập tay, chống trùng theo từng thương hiệu, cảnh báo khi gõ | ✅ |
| **Tạo nội dung** (`#/create`): AI viết bài từ chủ đề / ý tưởng; sửa bài; **biến thể Facebook / YouTube / TikTok** (AI hoặc cắt ghép, ép giới hạn ký tự) | ✅ Video: GĐ3 |
| Việc nền (`jobs.py`): AI chạy nền, giao diện hỏi tiến độ; lỗi hiện trên Tổng quan | ✅ Bản tối giản |
| **Video** (`content/video.py`): engine Motion graphics / Slideshow / Skill Claude; giọng VieNeu theo thương hiệu; màu, logo, nhạc nền, intro/outro; ảnh bìa; bản 16:9; sửa lời thoại & dựng lại; nhập video có sẵn | ✅ Dựng thật 18/12 |
| Tài sản thương hiệu (`data/brands/<slug>/assets/`): logo, ảnh, nhạc, intro, outro, font — trang Thương hiệu → 🎬 Video & giọng đọc | ✅ |
| **Studio lồng tiếng** (`#/studio`, chép ClipForge, API `/api/studio/…`) + **Thư viện video** (`#/library`) | ✅ |
| Tự động hoá theo công thức, thống kê | ⏳ GĐ4–5 |
| Git | ✅ `main` → github.com/is-buiquocdoanh/OmniCast (remote SSH alias `github-doanh`, như Tool_TTS) |

## 2. Việc tiếp theo

1. (Người dùng) Thử thật có kiểm soát: nhập app Facebook ở trang Kết nối, đăng ký Redirect URI
   `http://localhost:7870/api/oauth/facebook/callback` trong app Meta, kết nối, đăng 1 bài lên 1 Page thử. AI không tự đăng thật.
2. (Người dùng) Thử đăng video: Reels (Facebook) + Shorts (YouTube) + TikTok hộp nháp với 1 video đã dựng.
3. Giai đoạn 4 — Tự động hoá 24/7 (`docs/04-lo-trinh.md`): bảng `recipes` theo thương hiệu, worker jobs có hàng đợi + khoá GPU,
   nghiên cứu nguồn (`content/research.py`), email caption TikTok (`notify.py`).

## 3. Cách chạy

```bash
# Linux / Ubuntu
uv venv --python 3.10 .venv && uv pip install -p .venv -e ".[dev]"
.venv/bin/python server.py                  # http://127.0.0.1:7870  (--port, --no-browser, --no-scheduler)
.venv/bin/python -m pytest                  # 85 test, không cần mạng/GPU/AI thật (cần ffmpeg cho test video)
uvx ruff check omnicast tests server.py
```
```powershell
# Windows
uv venv --python 3.10 .venv; uv pip install -p .venv -e ".[dev]"
.\.venv\Scripts\python.exe server.py
.\.venv\Scripts\python.exe -m pytest
```

- Chạy cô lập (thử nghiệm, không đụng dữ liệu thật): đặt `OMNICAST_DATA_DIR`, `OMNICAST_PRIVATE_DIR`, `OMNICAST_OUTPUT_DIR`, `OMNICAST_WORKSPACE_DIR`,
  `OMNICAST_VOICES_DIR`; thêm `OMNICAST_TTS=mock` để không nạp VieNeu (giọng = tiếng bíp, dựng video vài giây).
- Video cần FFmpeg; giọng VieNeu cần `uv pip install -p .venv -e ".[media,gpu]"` (torch CUDA ~ vài GB, lần đầu tải mô hình từ Hugging Face).
- Kiến trúc: `docs/02-kien-truc.md`. CSDL: `docs/03-mo-hinh-du-lieu.md`.

## 4. Lưu ý kỹ thuật (bẫy đã gặp)

- **Máy Linux có ROS 2 Humble:** `PYTHONPATH` chứa `/opt/ros/humble/...` → pytest nạp plugin `launch_testing` của ROS và lỗi
  `No module named 'yaml'`. Chạy test bằng `env -u PYTHONPATH .venv/bin/python -m pytest` (hoặc mở terminal không `source` ROS).
- Đường dẫn trong `config.py` được đọc **lúc dùng** (`config.db_path()`, `config.DATA_DIR`) để test `monkeypatch` được — không chép giá trị ra biến module khác lúc import.
- Kiểm tra giao diện bằng Playwright trên máy Linux này: chưa có Chromium của Playwright → dùng `p.chromium.launch(channel="chrome")` (Chrome hệ thống),
  Python có playwright sẵn ở `../Tool_TTS/.venv`.
- Các lỗi đã gặp ở ClipForge cần nhớ khi chép code: `docs/05-tai-su-dung-clipforge.md` mục cuối.
- **Test không bao giờ gọi AI thật:** `tests/conftest.py` đặt AI mặc định = `mock`, chặn tự tìm `claude`/`agy` trên máy,
  và cho việc nền chạy đồng bộ (`jobs.RUN_IN_THREAD = False`). Test mới cần AI khác → tự `monkeypatch` `providers.complete_json`.
- **Chống trùng ý tưởng** dùng `ideas.score` (≥ 2 từ khoá chung / số từ của chủ đề ngắn hơn ≥ 0,6). Hai ý tưởng cùng một chủ đề
  nhiều từ (vd "Mẹo: ROS 2 Humble" và "Lỗi: ROS 2 Humble") bị coi là trùng — cố ý, giống ClipForge.
- Claude Code CLI trên máy Linux này không nằm trong PATH; `find_claude_cli` tự tìm bản đi kèm extension VS Code.
- Giao diện: viết JS xong nên kiểm tra cú pháp bằng `node --check` (đổi đuôi thành `.mjs`) — lỗi thừa dấu ngoặc làm cả trang trắng.
- **Test không bao giờ gọi mạng thật:** `conftest.py` vá `httpx.get/post/put` để báo lỗi; test nền tảng dùng fixture `net` (`FakeNet`)
  — khai báo phản hồi theo URL. Test dùng `create_app(run_scheduler=False)`.
- **OAuth redirect** luôn là `http://localhost:{cổng}/api/oauth/{facebook|youtube|tiktok}/callback` (không phải 127.0.0.1) — phải khớp
  đúng chuỗi đã đăng ký trong app. Trang callback gửi `postMessage(..., "*")` vì cửa sổ chính có thể mở bằng 127.0.0.1.
- `_pending` state OAuth nằm trong RAM (10 phút) → khởi động lại server giữa chừng thì phải bấm Kết nối lại.
- E2E chạy lại trên cùng thư mục dữ liệu sẽ trùng tên thương hiệu → xoá thư mục dữ liệu cô lập trước mỗi lần.
- Dừng server bằng PID (`ss -ltnp "sport = :7870"`), **không** `pkill -f` (giết luôn shell đang chạy lệnh).
- **Video:** test dùng `MockTTS` (`config.TTS_ENGINE = "mock"` trong conftest) + AI giả lập (mock nhận prompt có `"cues"`
  → gói video ngắn) — test dựng MP4 thật bằng FFmpeg (~25 s cho cả bộ). `HOME` trỏ vào tmp để không đọc skill thật ở `~/.claude/skills`.
- **Không chép nhạc `ES_…` của ClipForge** (Epidemic Sound, giấy phép không cho phát tán). Nhạc nền = tài sản `bgm` của thương hiệu,
  hoặc `assets/bgm/default.mp3` do người dùng tự đặt (không commit nhạc có bản quyền).
- Engine skill chép nguyên từ ClipForge, chỉ đổi import; nó gọi `topics.avoid_block()` / `settings.load()` → `content/skill_ctx.py`
  đọc thương hiệu đang làm qua `contextvars` (`with skill_ctx.use(brand)` trong việc nền). Skill tự có thì `id` dạng `claude:<tên>`.
- `profile.video` được gộp theo khoá khi PATCH thương hiệu (không mất các mục khác), nhưng `video` là một khoá → giao diện gửi cả bộ.
- Đổi khung `edit.reframe`: chế độ blur dùng ảnh nhỏ 1/4 làm nền rồi phóng to (nhanh hơn gblur trên khung 1080p).
- **Git:** remote phải dùng alias SSH `github-doanh` (`git@github-doanh:is-buiquocdoanh/OmniCast.git`); `git@github.com:` đăng nhập
  bằng tài khoản khác (doanhbq-coder) → bị từ chối quyền.
- TikTok hộp nháp **không** mang caption sang app — người dùng chép caption ở trang Duyệt. YouTube/TikTok không nhận bài chữ;
  bài viết chỉ đăng được lên Facebook (`check_capability`).

## 5. Nhật ký

### 18/12/2026: Đưa lên GitHub (Claude Code)
- `git init` nhánh `main`, commit đầu (giai đoạn 0–3), đẩy lên github.com/is-buiquocdoanh/OmniCast. Đã kiểm tra: không có
  `data/`, `output/`, `workspace/`, `.local_private/`, giọng clone, key thật (chỉ key giả trong test).

### 18/12/2026: Giai đoạn 3 — Video & Studio (Claude Code)
- Yêu cầu: "làm tiếp giai đoạn 3 đi, xong tự test luôn".
- Chép từ ClipForge `545be41`: `media/tts.py` (+ `MockTTS`), `dub.py`, `bgm.py` (theo brand), engine skill (`skill_video`, `skill_3d`,
  `skill_agent`, `skill_style`, `skill_runner`, `parts3d`, `cover_art`, `cover_runner`, `content/skills.py`), Studio (`web/studio.html`,
  `js/studio.js`, `css/studio.css`, `api/studio.py` → `/api/studio/…`).
- Mới: `media/render.py` (Theme brand: màu/tên/logo/font, cảnh có ảnh = slideshow, thumbnail dọc/ngang), `media/produce.py`,
  `media/edit.py` (đổi khung 9:16↔16:9, nối intro/outro), `media/assets.py`, `content/video_plan.py` (theo hồ sơ brand),
  `content/video.py` (điều phối, nhập video, bản khung, dựng lại, sửa lời thoại), `content/skill_ctx.py`, `files.py`, `api/videos.py`;
  `/out` + `/work` phục vụ file; kênh YouTube có `video_format` (dọc/ngang) → bài đăng tự chọn bản 9:16/16:9.
  Giao diện: tab Video ở Tạo nội dung, Thương hiệu → 🎬 Video & giọng đọc (cài đặt + tài sản), trang Thư viện video, Studio, xem video ở Duyệt.
- `numpy`, `soundfile`, `pillow` vào phụ thuộc chính; `vieneu`, `playwright`, `segno` ở extras `media`.
- Kiểm thử: **85 pytest** + ruff sạch + `node --check` mọi file JS (thêm `tests/test_video.py`, 16 test, dựng MP4 thật bằng FFmpeg).
  E2E Playwright (server cô lập 7872, giọng + AI giả lập): tải 5 tài sản, lưu cài đặt video (hồ sơ cũ còn nguyên), làm video slideshow
  (7 s, 20,3 s, có bản 16:9, nhạc nền), tạo bài đăng, video motion graphics cho thương hiệu 2, sửa lời thoại + dựng lại, Thư viện 4 video,
  Studio nhúng chạy, Duyệt có video xem trước; điện thoại 390 px không tràn; 0 lỗi JS; log server không có ERROR.
  **Thật (server cô lập 7873, VieNeu GPU + Claude Code Sonnet):** Bếp nhà Mai "Cá kho vừa tanh vừa nát? Coi chừng 3 lỗi này" (30,5 s, 40 s dựng,
  xưng "Mai/cả nhà"), Atlas Robotics "Robot có LiDAR, sao vẫn đâm vào kính?" (30,5 s + bản 16:9, AI tự phiên âm "lai-đa"), Bếp nhà Mai
  giọng Trúc Ly + nhạc nền (25,5 s, 27 s dựng); engine skill `robotics-tiktok-video` (không tác tử): 59,4 s 1080×1920 có ảnh bìa đầu + bản 16:9
  trong 84 s; Studio xuất video giọng Trúc Ly, 2/2 câu khớp. Kiểm tra phổ âm thanh: giọng thật (không phải tiếng bíp).
- Chưa làm: crop thông minh theo chủ thể; chép skill `atlas-lesson-video`; chưa đăng thật video lên nền tảng (người dùng tự thử);
  Studio chưa nạp được video của dự án (chỉ nạp phụ đề, như ClipForge).

### 18/12/2026: Giai đoạn 2 — Nhiều kênh & đăng bài (Claude Code)
- Yêu cầu: "làm tiếp giai đoạn 2 đi, xong tự test luôn".
- Mới: migration 3 (`posts`, `post_attempts`); `platforms/` viết lại theo giao diện mới (`Auth`, `PostRequest`, `PostResult`),
  `http.py`, `connections.py`, `facebook.py`, `youtube.py`, `tiktok.py` (tách từ ClipForge `social/publish.py`, giữ các chỗ sửa lỗi);
  `media/probe.py`; `publishing/service.py`; `automation/scheduler.py`; API `/api/connections…`, `/api/oauth/{p}/callback`, `/api/posts…`,
  `/api/contents/{id}/posts|targets`, `/api/channels/{id}/tiktok-creator`; kênh có `settings` (khung giờ, quyền riêng tư YouTube, chế độ TikTok);
  trang Kết nối, Duyệt, Lịch; hộp "Đăng lên kênh" trong Tạo nội dung; Tổng quan thêm số bài, kết nối lỗi, trạng thái bộ lập lịch.
- Kiểm thử: **71 pytest** + ruff sạch + `node --check` mọi file JS. E2E Playwright (Chrome) trên server cô lập cổng 7872, bộ lập lịch bật:
  lưu app Facebook (secret không lộ ra giao diện, Redirect URI đúng), nút Kết nối mở đúng URL OAuth Facebook (chặn, không gọi thật);
  tài khoản thử → 2 kênh gán 2 thương hiệu + khung giờ riêng; viết bài → tạo bài đăng → chờ duyệt → duyệt + đăng ngay ✅;
  bài hẹn sau 1 phút được bộ lập lịch tự đăng (~45 s); thương hiệu duyệt tự động → vào thẳng lịch; kéo thả trên Lịch đổi ngày giữ giờ;
  hộp xác nhận TikTok Direct: quyền riêng tư không chọn sẵn, chưa chọn / chưa tick đồng ý thì không gửi gì; điện thoại 390 px không tràn; 0 lỗi JS.
- Lỗi gặp & sửa: ghi chú kết quả hiện "published" tiếng Anh; bài đăng sớm vẫn nằm ở ô giờ hẹn trên Lịch (nay `scheduled_at = published_at`);
  trường `audited` TikTok là ô chữ tự do (nay là ô chọn) và không xoá được (nay chỉ trường `*secret` mới giữ giá trị cũ khi để trống);
  `postMessage` lệch origin localhost/127.0.0.1.
- Chưa làm: chưa OAuth/đăng thật với nền tảng nào (người dùng tự thử); thống kê (GĐ5); bài video (GĐ3).

### 18/12/2026: Giai đoạn 1 — AI & nội dung chữ theo thương hiệu (Claude Code)
- Yêu cầu: "làm tiếp giai đoạn 1, làm xong tự test luôn".
- Chép `ai/providers.py` từ ClipForge commit `545be41` (giữ nguyên, chỉ viết lại `_mock`); `storage/secrets.py` (`.local_private/secrets.json`).
- Mới: `content/prompts.py` (`brand_context` ghép hồ sơ vào mọi prompt, `ai_choice`: yêu cầu > AI riêng thương hiệu > mặc định),
  `content/ideas.py`, `content/store.py`, `content/article.py`, `content/variants.py`, `jobs.py`, migration 2; API `/api/ai`, `/api/brands/{id}/ideas…`,
  `/api/ideas/{id}`, `/api/contents…`, `/api/jobs…`; trang Cài đặt AI, Ý tưởng, Tạo nội dung; hồ sơ thương hiệu đầy đủ; Tổng quan thêm số liệu + lỗi gần đây.
- `anthropic`, `openai` chuyển vào phụ thuộc chính (`pyproject.toml`).
- Kiểm thử: 46 pytest + ruff sạch (thêm `test_content.py`, `test_ai_json.py` + `test_antigravity.py` chép từ ClipForge).
  E2E Playwright (Chrome) trên server cô lập, AI giả lập: Cài đặt AI → 2 thương hiệu + hồ sơ (lưu và tải lại đúng) → AI gợi ý 5 ý tưởng
  → nhập tay + cảnh báo trùng → viết bài từ ý tưởng → sửa biến thể TikTok + lưu → biến thể nhanh → bài cho thương hiệu 2; điện thoại 390 px không tràn; 0 lỗi JS.
  **AI thật (Claude Code, Sonnet 5.5):** 3 ý tưởng robotics đúng chuyên môn (25 s); 2 bài song song (18 s): Atlas Robotics giọng kỹ thuật
  (LiDAR, bước góc, `angle_increment`), Bếp nhà Mai giọng ấm áp xưng "Mai" gọi "cả nhà"; hashtag thương hiệu tự gắn; biến thể YouTube/TikTok đúng kiểu.
- Lỗi gặp: thừa `)` trong `brands.js` làm trang Thương hiệu trắng — bắt được nhờ E2E.
- Chưa làm: viết bài từ nguồn tin (GĐ4); job chưa huỷ được; AI mặc định khi mới cài là "Claude (Anthropic)" — người dùng phải chọn ở Cài đặt AI.

### 18/12/2026: Khởi tạo dự án OmniCast (Claude Code)
- Yêu cầu: từ nền ClipForge (chỉ một lĩnh vực) xây công cụ tổng quát: xây kênh Facebook/YouTube/TikTok, tự tạo video & bài viết,
  quản lý nhiều Page/kênh, có trình xử lý video như cũ; tự đặt tên, tạo thư mục, tài liệu đầy đủ để dùng AI khác khi hết token.
- Tên: **OmniCast** ("omni" = mọi kênh, "cast" = phát sóng). Thư mục `/home/neo/jayson_ws/OmniCast`, cạnh `Tool_TTS`.
- Quyết định (ADR): giữ stack ClipForge để chép module (0001); mô hình Thương hiệu → Kênh → Nội dung → Bài đăng (0002); adapter theo nền tảng (0003).
- Đã làm: tài liệu (tầm nhìn, kiến trúc, mô hình dữ liệu, lộ trình 6 giai đoạn, bảng ánh xạ chép từ ClipForge + các lỗi phải giữ cách sửa,
  quy định nền tảng, quy ước code, prompt bàn giao cho AI khác); khung code chạy được (config, db + migration 1, thương hiệu, kênh,
  adapter mock, chặn Origin lạ cho POST/PUT/PATCH/DELETE, giao diện khung).
- Kiểm thử: 17 pytest + ruff sạch; server thật (dữ liệu cô lập) tạo thương hiệu/kênh qua API; Playwright (Chrome) desktop 1280 + mobile 390,
  sáng/tối: tạo thương hiệu trên giao diện, không lỗi JS.
- Chưa làm: `git init`/repo GitHub (chờ người dùng); mọi thứ từ Giai đoạn 1 trở đi. ClipForge không bị sửa gì.
