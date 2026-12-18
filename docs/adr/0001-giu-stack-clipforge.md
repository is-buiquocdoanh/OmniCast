# 0001 — Giữ công nghệ của ClipForge

- **Ngày:** 18/12/2026
- **Trạng thái:** Đã chấp nhận
- **Người quyết định:** AI đề xuất khi khởi tạo dự án; người dùng có thể đổi

## Bối cảnh
ClipForge (Python 3.10, FastAPI, SQLite, HTML/CSS/JS thuần không build) đã chạy thật: TTS VieNeu (GPU, PyTorch), lồng tiếng,
dựng video, đăng 3 nền tảng, lập lịch 24/7. OmniCast cần tái sử dụng tối đa và phải chạy trên máy cá nhân Windows có GPU.
Người dùng hay chuyển giữa nhiều AI — code càng ít "phép màu" (build, ORM, framework) càng dễ cho AI khác đọc.

## Các lựa chọn
1. Giữ nguyên stack ClipForge — chép module được ngay; một tiến trình, không cần cài thêm dịch vụ.
2. Next.js/React + Postgres + Redis/Celery — giao diện "xịn" hơn, đa người dùng tốt hơn; nhưng phải viết lại hết, cài nặng trên Windows,
   TTS vẫn phải là Python → hai ngôn ngữ.
3. Python + SQLAlchemy/Alembic — chuẩn hơn về migration; thêm phụ thuộc, khác code cũ.

## Quyết định
Lựa chọn 1. SQLite + migration bằng `PRAGMA user_version` (như ClipForge). Job nền lưu bảng `jobs` thay vì RAM.

## Hệ quả
- Chép module ClipForge gần như nguyên vẹn.
- Giới hạn: một máy, ít người dùng đồng thời. Khi cần agency nhiều người dùng (GĐ6) có thể chuyển Postgres — tầng `storage/db.py`
  là điểm duy nhất phải đổi nếu giữ SQL chuẩn (tránh cú pháp riêng SQLite khi viết truy vấn mới).
