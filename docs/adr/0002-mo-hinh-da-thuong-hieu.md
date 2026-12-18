# 0002 — Mô hình đa thương hiệu: Thương hiệu → Kênh → Bài đăng

- **Ngày:** 18/12/2026
- **Trạng thái:** Đã chấp nhận

## Bối cảnh
ClipForge gắn cứng một lĩnh vực: chủ đề, giọng văn, Page, lịch đều nằm trong `automation.json` toàn cục.
Người dùng muốn nhiều lĩnh vực, nhiều Page/kênh.

## Các lựa chọn
1. Nhân bản ClipForge cho mỗi lĩnh vực (mỗi thư mục một bản) — đơn giản nhưng không quản lý tập trung, hạn mức YouTube/AI bị chia mù.
2. Một app, khái niệm **Thương hiệu** chứa hồ sơ nội dung; **Kênh** là tài khoản nền tảng gán vào thương hiệu; **Nội dung** thuộc thương hiệu;
   **Bài đăng** = nội dung × kênh.
3. Chỉ có Kênh, mỗi kênh tự có hồ sơ — trùng lặp khi một thương hiệu có 3 nền tảng cùng giọng văn.

## Quyết định
Lựa chọn 2. Một nội dung gốc sinh nhiều bài đăng (biến thể theo nền tảng). Kênh có thể chưa gán thương hiệu (`brand_id NULL`)
ngay sau khi OAuth lấy về.

## Hệ quả
- Mọi bảng nội dung có `brand_id`; mọi prompt AI ghép `brand_context(brand)`.
- Chống trùng chủ đề, nguồn tin theo từng thương hiệu.
- Hạn mức dùng chung (YouTube API, Claude Pro) phải được scheduler phân phối giữa các thương hiệu.
