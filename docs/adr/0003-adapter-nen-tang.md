# 0003 — Adapter cho từng nền tảng

- **Ngày:** 18/12/2026
- **Trạng thái:** Đã chấp nhận

## Bối cảnh
`studio/social/publish.py` của ClipForge (658 dòng) gộp OAuth + đăng của 3 nền tảng, mỗi nền tảng chỉ một tài khoản.
OmniCast cần nhiều tài khoản mỗi nền tảng và sẽ thêm nền tảng mới (Instagram, Threads, Zalo OA).

## Quyết định
Mỗi nền tảng một file trong `omnicast/platforms/`, cài giao diện `PlatformAdapter` (`base.py`) và đăng ký vào `REGISTRY`.
Phần còn lại (publishing, scheduler, giao diện) chỉ gọi qua `get_adapter(platform)`. Có `mock` adapter cho test và demo.

## Hệ quả
- Thêm nền tảng = thêm một file + test, không sửa publishing/scheduler.
- Token theo `connection_id`, adapter nhận `channel` (dict) nên tự nhiên hỗ trợ nhiều tài khoản.
