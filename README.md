# OmniCast

**Một bảng điều khiển — mọi kênh.** Công cụ xây và vận hành nhiều kênh Facebook, YouTube, TikTok cùng lúc:
AI tự tạo video & bài viết theo từng thương hiệu, lên lịch, duyệt, đăng; quản lý nhiều Page / kênh / tài khoản;
có trình xử lý video (lồng tiếng tiếng Việt, phụ đề, nhạc nền, cắt ghép) kế thừa từ ClipForge.

> Trạng thái: **Giai đoạn 0 — khung dự án** (xem [LICH_SU.md](LICH_SU.md) và [lộ trình](docs/04-lo-trinh.md)).

## Khác gì ClipForge?

| | ClipForge (`../Tool_TTS`) | OmniCast |
|---|---|---|
| Lĩnh vực | 1 (robotics/nhúng) | Không giới hạn — mỗi **Thương hiệu** một lĩnh vực, giọng văn, đối tượng riêng |
| Kênh | 1 Page FB + 1 TikTok + 1 YouTube | Nhiều Page, nhiều kênh YouTube, nhiều tài khoản TikTok, gom theo thương hiệu |
| Tự động hoá | 1 bộ lịch toàn cục | Lịch theo từng kênh, công thức nội dung theo từng thương hiệu |
| Định dạng | Video dọc, video bài học, bài viết | + Shorts/Reels/video dài/carousel ảnh, 1 nội dung → nhiều biến thể theo nền tảng |
| Đo lường | — | Thống kê lượt xem/tương tác theo kênh, gợi ý giờ đăng |

## Chạy thử

```bash
# Linux / Ubuntu
uv venv --python 3.10 .venv
uv pip install -p .venv -e ".[dev]"
.venv/bin/python server.py            # mở http://127.0.0.1:7870
.venv/bin/python -m pytest
```

```powershell
# Windows
uv venv --python 3.10 .venv
uv pip install -p .venv -e ".[dev]"
.\.venv\Scripts\python.exe server.py
.\.venv\Scripts\python.exe -m pytest
```

Cổng mặc định **7870** (ClipForge dùng 7860 — chạy song song được).
Giọng đọc VieNeu (nặng, nên có GPU NVIDIA) + engine skill 3D cài thêm: `uv pip install -p .venv -e ".[media,gpu]"`.
Cần **FFmpeg** (Windows: `winget install ffmpeg`; Ubuntu: `sudo apt install ffmpeg`). Chạy thử không cần GPU: đặt `OMNICAST_TTS=mock`.

## Tài liệu

| File | Nội dung |
|---|---|
| [AGENTS.md](AGENTS.md) | Quy tắc cho mọi AI (Claude, Gemini/Antigravity, Codex, Cursor…) |
| [LICH_SU.md](LICH_SU.md) | Trạng thái hiện tại, việc tiếp theo, nhật ký từng phiên |
| [docs/01-tam-nhin.md](docs/01-tam-nhin.md) | Sản phẩm làm gì, cho ai, phạm vi |
| [docs/02-kien-truc.md](docs/02-kien-truc.md) | Kiến trúc, module, luồng dữ liệu |
| [docs/03-mo-hinh-du-lieu.md](docs/03-mo-hinh-du-lieu.md) | Bảng CSDL và vòng đời trạng thái |
| [docs/04-lo-trinh.md](docs/04-lo-trinh.md) | Lộ trình theo giai đoạn, checklist việc |
| [docs/05-tai-su-dung-clipforge.md](docs/05-tai-su-dung-clipforge.md) | Chép gì từ ClipForge, sửa gì khi chép |
| [docs/06-nen-tang-mang-xa-hoi.md](docs/06-nen-tang-mang-xa-hoi.md) | Facebook / YouTube / TikTok: quyền, hạn mức, quy định |
| [docs/07-quy-uoc-code.md](docs/07-quy-uoc-code.md) | Quy ước code, test, giao diện |
| [docs/08-ban-giao-cho-ai.md](docs/08-ban-giao-cho-ai.md) | Prompt mẫu để giao việc cho AI khác khi hết token |
| [docs/adr/](docs/adr/) | Các quyết định kiến trúc (ADR) |
