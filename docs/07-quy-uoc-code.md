# 07 — Quy ước code

## Python

- Python ≥ 3.10, `from __future__ import annotations` đầu mỗi file. Ruff: `uvx ruff check omnicast tests server.py` (cấu hình trong `pyproject.toml`, dòng 120).
- Docstring đầu module (1–2 dòng tiếng Việt) nói module làm gì. Comment tiếng Việt, giải thích **vì sao**, không kể lại code.
- Đường dẫn: chỉ lấy từ `omnicast.config`. Không `os.getcwd()`, không ghép chuỗi đường dẫn bằng tay.
- Truy cập CSDL qua `omnicast.storage.db.connect()` (context manager, tự commit). Không giữ kết nối lâu.
- Lớp nghiệp vụ (`brands/`, `publishing/`, …) trả `dict` thuần; lỗi người dùng gây ra → `ValueError("thông điệp tiếng Việt")`.
  Lớp API đổi `ValueError` → HTTP 400, không tìm thấy → 404 (`LookupError`).
- Gọi mạng: `httpx` với `timeout` rõ ràng. Không bao giờ log token/key.
- Tiến trình con trên Windows: `PYTHONIOENCODING=utf-8`, `PYTHONUTF8=1`, `creationflags=CREATE_NO_WINDOW`.

## API

- Tiền tố `/api/`. Một file router cho một nhóm (`api/brands.py` → `/api/brands…`).
- Thân request: `dict` hoặc model Pydantic nhỏ. Trả JSON; danh sách trả `{"items": [...]}`.
- Việc lâu (> 2 s: gọi AI, dựng video, đăng) → tạo job, trả `{"job_id": …}`; giao diện hỏi `/api/jobs/{id}`.

## Giao diện

- `web/index.html` + `js/app.js` (hash router) + `js/lib.js` (`api()`, `toast()`, `h()`) + `js/pages/<trang>.js`.
- Mỗi trang export `async function render(root, ctx)`; khi chuyển trang **thay `#view` bằng phần tử mới** (tránh chồng sự kiện — lỗi từng gặp ở ClipForge).
- Màu/khoảng cách dùng biến CSS trong `css/app.css` (`--bg`, `--text`, `--accent`…); hỗ trợ sáng/tối; theme lưu `localStorage` chuỗi thô.
- Mọi chữ hiển thị tiếng Việt. Không chèn HTML từ dữ liệu người dùng bằng `innerHTML` — dùng `textContent` / hàm `h()`.

## Test

- `pytest`; `tests/conftest.py` đặt `OMNICAST_*_DIR` vào `tmp_path` và nạp lại `omnicast.config` → test không đụng dữ liệu thật.
- Mỗi tính năng mới có ít nhất 1 test đường đi chính + 1 test lỗi. Gọi mạng → mock. AI → provider `mock`.
- Không có test cho media nặng thì **dựng thử thật** và ghi kết quả vào Nhật ký.

## Git

- Nhánh `main`. Thông điệp commit tiếng Việt, câu ngắn nói **làm gì** (vd "Thêm adapter Facebook nhiều Page").
- Chỉ commit khi người dùng yêu cầu. Trước commit: pytest + ruff sạch, `git status` không có file bí mật/dữ liệu.
