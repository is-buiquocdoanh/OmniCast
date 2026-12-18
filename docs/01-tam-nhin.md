# 01 — Tầm nhìn sản phẩm

## Một câu

OmniCast giúp **một người** vận hành **nhiều thương hiệu**, mỗi thương hiệu có **nhiều kênh** (Facebook Page, kênh YouTube,
tài khoản TikTok), với nội dung (video + bài viết) do AI tạo theo đúng lĩnh vực và giọng văn của thương hiệu đó,
người dùng chỉ việc **duyệt** — hoặc để tự chạy 24/7.

## Người dùng

- Chủ dự án: tự xây nhiều kênh ở nhiều lĩnh vực (robotics, công nghệ, giáo dục, bán hàng, review…).
- Về sau có thể là: team nhỏ / agency quản lý kênh cho khách (cần phân quyền — **chưa làm ở bản đầu**).

## Khái niệm cốt lõi

| Khái niệm | Ý nghĩa | Ví dụ |
|---|---|---|
| **Thương hiệu** (brand) | Một "kênh nội dung" logic: lĩnh vực, đối tượng, giọng văn, giọng đọc, mẫu video, nguồn tin | "Atlas Robotics", "Bếp nhà Mai", "Review đồ công nghệ" |
| **Kênh** (channel) | Một tài khoản cụ thể trên một nền tảng, thuộc một thương hiệu | Page FB "Atlas Robotics VN", kênh YouTube "@atlasrobotics", TikTok "@atlas.ai" |
| **Kết nối** (connection) | Đăng nhập OAuth với nền tảng; một kết nối có thể mở ra nhiều kênh | 1 tài khoản Facebook quản lý 5 Page |
| **Ý tưởng** (idea) | Chủ đề thô, từ AI/nghiên cứu/người dùng nhập | "So sánh LiDAR 2D và 3D" |
| **Nội dung** (content) | Sản phẩm gốc: kịch bản + video/ảnh/chữ | 1 video dọc 60 s + caption gốc |
| **Bài đăng** (post) | Nội dung × một kênh: caption, tiêu đề, hashtag, giờ đăng riêng theo nền tảng | Video trên lên Reels Page A 8:00, Shorts YouTube 12:00, TikTok hộp nháp |
| **Công thức** (recipe) | Quy trình tự động: nguồn → AI → định dạng → kênh đích → lịch | "Mỗi ngày 2 video kiến thức + 1 bài tin tức" |
| **Mẫu video** (template) | Cách dựng video: skill Claude, motion graphics, 3D, slideshow ảnh | `robotics-3d-explainer`, `slideshow-tin-tuc` |

## Tính năng (theo mức ưu tiên)

### P0 — phải có cho bản dùng được đầu tiên
1. Quản lý thương hiệu: tạo/sửa, hồ sơ (lĩnh vực, đối tượng, giọng văn, bài mẫu, từ cấm, hashtag mặc định).
2. Kết nối nhiều tài khoản: Facebook (nhiều Page), YouTube (nhiều kênh), TikTok (nhiều tài khoản); gán kênh vào thương hiệu.
3. Tạo nội dung bằng AI theo thương hiệu: bài viết, video (dùng lại các engine của ClipForge).
4. Hàng đợi + lịch đăng **theo từng kênh**; duyệt tay / tự duyệt theo thương hiệu.
5. Đăng đa kênh: 1 nội dung → nhiều bài đăng, caption tự viết lại cho từng nền tảng.
6. Studio xử lý video (lồng tiếng, phụ đề, nhạc nền, cắt) — mang nguyên từ ClipForge.
7. Lịch nội dung dạng lịch tuần/tháng, lọc theo thương hiệu/kênh.

### P1 — làm ngay sau
8. Ngân hàng ý tưởng + nghiên cứu nguồn theo từng thương hiệu (RSS, Google News, GitHub, YouTube trending…).
9. Thống kê: lượt xem, tương tác, người theo dõi theo kênh; bài tốt nhất; giờ đăng hiệu quả.
10. Tái chế nội dung: video dài → nhiều clip ngắn; bài viết → video slideshow; video → bài viết.
11. Thư viện tài sản theo thương hiệu: logo, intro/outro, nhạc nền, font, màu, giọng clone.
12. Mẫu video mới không cần Claude Code: slideshow ảnh + giọng đọc, video trích dẫn, video danh sách top N.

### P2 — để sau
13. Hộp thư bình luận gom các kênh (đọc + trả lời có duyệt), AI gợi ý trả lời.
14. Nhiều người dùng + phân quyền (chủ / biên tập / duyệt).
15. Instagram, Threads, Zalo OA.
16. A/B thử tiêu đề/thumbnail.

## Ngoài phạm vi (không làm)

- Tăng tương tác giả: tự like, tự comment hàng loạt, mua view, nuôi nick ảo, đăng nhập bằng cookie/tự động hoá trình duyệt để đăng.
- Tải lại video người khác để đăng lại (reup) — chỉ hỗ trợ nội dung tự tạo hoặc có quyền.
- Vượt quy định nền tảng (TikTok Direct Post không xác nhận, vượt hạn mức API).

## Tiêu chí "bản dùng được" (MVP)

- Tạo được ≥ 2 thương hiệu khác lĩnh vực; mỗi thương hiệu có ≥ 1 Page FB + 1 kênh YouTube + 1 TikTok.
- Bật tự động: mỗi thương hiệu tự ra nội dung đúng lĩnh vực, vào hàng đợi đúng kênh, đúng giờ của kênh đó.
- Duyệt 1 nội dung → đăng được lên 3 nền tảng với caption khác nhau.
- Chạy 24/7 một tuần không chết lặng lẽ; lỗi hiện rõ trên Tổng quan.
