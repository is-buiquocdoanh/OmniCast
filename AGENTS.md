# Hướng dẫn cho mọi AI làm việc trên OmniCast

> File này dùng chung cho **mọi trợ lý AI** (Claude Code, Antigravity/Gemini, Codex, Cursor, Copilot…).
> `CLAUDE.md` và `GEMINI.md` chỉ trỏ về đây. Sửa quy tắc thì sửa ở **file này**.

## Bắt đầu mỗi phiên (bắt buộc, theo thứ tự)

1. Đọc `LICH_SU.md` — **Trạng thái hiện tại**, **Việc tiếp theo**, mục Nhật ký gần nhất.
2. Đọc `docs/04-lo-trinh.md` — tìm giai đoạn đang làm và ô `[ ]` đầu tiên chưa xong.
3. Chỉ khi cần: `docs/02-kien-truc.md` (module nào làm gì), `docs/03-mo-hinh-du-lieu.md` (bảng CSDL),
   `docs/05-tai-su-dung-clipforge.md` (chép code từ dự án cũ), `docs/06-nen-tang-mang-xa-hoi.md` (API FB/YouTube/TikTok).
4. Làm **một việc nhỏ trọn vẹn** (code + test + tài liệu), không ôm nhiều giai đoạn một lúc.

## Kết thúc mỗi phiên (bắt buộc)

- Thêm mục vào **Nhật ký** trong `LICH_SU.md` (ngày, yêu cầu, đã làm, chưa làm, lỗi gặp phải).
- Cập nhật **Trạng thái hiện tại** + **Việc tiếp theo** để AI sau (có thể là AI khác) làm tiếp được ngay.
- Đánh dấu `[x]` trong `docs/04-lo-trinh.md` cho việc đã xong.
- Quyết định kiến trúc mới → thêm file `docs/adr/NNNN-ten.md` (theo mẫu `docs/adr/0000-mau.md`).

## Quy tắc

- Trả lời người dùng bằng **tiếng Việt**. Comment trong code, chữ trên giao diện, thông báo lỗi: **tiếng Việt**.
  Tên biến/hàm/bảng: tiếng Anh, `snake_case`.
- Chạy được trên **Windows** (máy chính) và **Linux/Ubuntu**. Mọi đường dẫn lấy từ `omnicast/config.py`, dùng `pathlib`.
- Backend: package `omnicast/` (FastAPI). Mỗi nhóm API một file trong `omnicast/api/`. Logic nghiệp vụ **không** nằm trong file API.
- Giao diện: HTML/CSS/JS thuần (ES module), **không build**, không framework.
- CSDL: SQLite `data/omnicast.db`; đổi cấu trúc bảng **chỉ bằng migration mới** cuối danh sách `MIGRATIONS` trong
  `omnicast/storage/db.py` — không sửa migration cũ.
- **Mọi dữ liệu nội dung phải gắn `brand_id`** (đa thương hiệu). Không có cài đặt "toàn cục" kiểu ClipForge cũ cho thứ thuộc về một thương hiệu.
- Mỗi nền tảng mạng xã hội là một **adapter** trong `omnicast/platforms/` theo giao diện `PlatformAdapter` (`base.py`).
  Code khác không gọi thẳng API Facebook/YouTube/TikTok.
- Bí mật (API key, token OAuth) chỉ nằm trong `.local_private/` (qua `omnicast/storage/secrets.py`), không bao giờ trả về giao diện,
  không ghi log, không commit.
- Git: không commit `.local_private/`, `data/`, `output/`, `workspace/`, `voices/*`. Kiểm tra không có key/token trước khi commit.
  Chỉ commit/push khi người dùng yêu cầu. Repo: `main` → `git@github-doanh:is-buiquocdoanh/OmniCast.git` (alias SSH `github-doanh`).
- Trước khi commit: `pytest` và `uvx ruff check omnicast tests server.py` phải sạch.
  - Windows: `.\.venv\Scripts\python.exe -m pytest` · Linux: `.venv/bin/python -m pytest`
- Sửa phần lồng tiếng/dựng video → **dựng thử một video thật**, không chỉ chạy test.

## An toàn khi thử nghiệm

- **Không đăng thật** lên Facebook/YouTube/TikTok khi test. Dùng adapter `mock` hoặc mock `httpx`.
- Không đọc `.local_private/` khi test. Chạy cô lập bằng biến môi trường:
  `OMNICAST_DATA_DIR`, `OMNICAST_PRIVATE_DIR`, `OMNICAST_OUTPUT_DIR`, `OMNICAST_WORKSPACE_DIR`, `OMNICAST_VOICES_DIR`
  (test đã tự làm trong `tests/conftest.py`). Thử video không cần GPU: `OMNICAST_TTS=mock` (giọng = tiếng bíp).

## Quy định nền tảng (không được vi phạm)

- **TikTok:** Direct Post không chọn sẵn quyền riêng tư, người dùng xác nhận **từng bài**. Tự động hoá chỉ được gửi **hộp nháp** (inbox).
- **Facebook:** mỗi Page dùng Page access token riêng; tôn trọng giới hạn tốc độ của Graph API.
- **YouTube:** hạn mức API theo ngày (xem `docs/06-nen-tang-mang-xa-hoi.md`); video tự động nên để `private`/`unlisted` cho tới khi được duyệt.
- Không làm tính năng giả mạo tương tác (tự like, tự comment hàng loạt, mua view, tài khoản ảo). Không cào dữ liệu trái điều khoản.

## Quan hệ với ClipForge (`../Tool_TTS`)

- OmniCast là bản **tổng quát hoá** của ClipForge. ClipForge vẫn chạy độc lập — **không sửa** `../Tool_TTS` khi làm OmniCast
  (trừ khi người dùng yêu cầu rõ).
- Chép code từ ClipForge theo bảng ánh xạ trong `docs/05-tai-su-dung-clipforge.md`; khi chép phải đổi `studio.` → `omnicast.`,
  đổi biến môi trường `VIENEU_*` → `OMNICAST_*`, và thêm `brand_id` / `channel_id` vào chỗ đang là cài đặt toàn cục.
- Ghim `vieneu==3.8.3` (code TTS dùng thuộc tính nội bộ của thư viện).
