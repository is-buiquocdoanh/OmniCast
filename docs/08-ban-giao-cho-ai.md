# 08 — Bàn giao cho AI khác (khi hết token)

Dự án được thiết kế để **bất kỳ AI nào** làm tiếp được: mọi trạng thái nằm trong `LICH_SU.md`, mọi việc nằm trong
`docs/04-lo-trinh.md`, quy tắc nằm trong `AGENTS.md`. AI không cần nhớ gì từ phiên trước.

## AI nào đọc file nào

| Công cụ | Tự đọc | Ghi chú |
|---|---|---|
| Claude Code | `CLAUDE.md` → `AGENTS.md` | Mạnh nhất cho việc nhiều file, dựng video bằng skill |
| Antigravity / Gemini CLI | `GEMINI.md` → `AGENTS.md` | Tốt cho viết code + tra web |
| Codex CLI, Cursor, Windsurf, Aider | `AGENTS.md` | Kinh nghiệm ClipForge: Codex từng gây lỗi hồi quy → **giao việc nhỏ, bắt chạy test** |
| GitHub Copilot | `.github/copilot-instructions.md` → `AGENTS.md` | |
| ChatGPT / Claude.ai trên web (không đọc được ổ đĩa) | — | Dán prompt "Web" bên dưới + nội dung các file nó cần |

## Prompt mẫu

### 1. Làm tiếp việc trong lộ trình (dùng nhiều nhất)

```
Bạn đang làm dự án OmniCast. Đọc AGENTS.md rồi LICH_SU.md (Trạng thái hiện tại + Việc tiếp theo)
và docs/04-lo-trinh.md. Làm ĐÚNG MỘT ô [ ] tiếp theo trong giai đoạn đang làm.
Yêu cầu: code + test; chạy pytest và `uvx ruff check omnicast tests server.py` cho sạch;
đánh dấu [x] trong lộ trình; thêm mục Nhật ký + cập nhật Trạng thái trong LICH_SU.md.
Không commit. Trả lời bằng tiếng Việt, cuối cùng tóm tắt đã làm gì, file nào đổi, còn gì dở.
```

### 2. Làm một việc cụ thể

```
Dự án OmniCast. Đọc AGENTS.md và LICH_SU.md trước.
Việc cần làm: <mô tả>.
Phạm vi: chỉ sửa <thư mục/file>. Không đổi cấu trúc CSDL trừ khi thêm migration mới.
Xong thì: pytest + ruff sạch, ghi Nhật ký trong LICH_SU.md, tiếng Việt.
```

### 3. Chép một module từ ClipForge

```
Dự án OmniCast. Đọc AGENTS.md, LICH_SU.md, docs/05-tai-su-dung-clipforge.md.
Chép module <tên, vd ai/providers.py> từ ../Tool_TTS/studio/ sang omnicast/ theo đúng "Quy tắc khi chép"
và giữ mọi cách sửa lỗi trong mục "Các lỗi ClipForge đã gặp". Không sửa gì trong ../Tool_TTS.
Chép + sửa test tương ứng. Ghi commit ClipForge đã chép vào Nhật ký.
```

### 4. Sửa lỗi

```
Dự án OmniCast. Đọc AGENTS.md và LICH_SU.md (mục Lưu ý kỹ thuật).
Lỗi: <thông báo lỗi / mô tả / bước tái hiện>.
Tìm nguyên nhân gốc trước khi sửa; viết test tái hiện lỗi (đỏ) → sửa → test xanh.
Ghi nguyên nhân + cách sửa vào Nhật ký và (nếu là bẫy dễ lặp lại) vào mục Lưu ý kỹ thuật.
```

### 5. Kiểm tra lại việc AI khác vừa làm

```
Dự án OmniCast. Đọc AGENTS.md, rồi mục Nhật ký mới nhất trong LICH_SU.md.
Xem `git diff` (hoặc các file được nhắc trong Nhật ký). Kiểm tra: đúng quy tắc AGENTS.md, có test,
không lộ key/token, không vi phạm quy định nền tảng, không phá tính năng cũ. Chạy pytest + ruff.
Liệt kê vấn đề theo mức nghiêm trọng; chỉ sửa khi tôi đồng ý.
```

### 6. Web (AI không đọc được ổ đĩa)

```
Tôi đang làm dự án OmniCast (Python 3.10 + FastAPI + SQLite + JS thuần, giao diện tiếng Việt).
Dưới đây là AGENTS.md, phần Trạng thái trong LICH_SU.md và các file liên quan.
Việc cần làm: <…>. Trả về nội dung file đầy đủ (hoặc diff) để tôi dán vào; giải thích ngắn bằng tiếng Việt.
--- AGENTS.md ---
<dán>
--- LICH_SU.md (mục 1) ---
<dán>
--- <file> ---
<dán>
```

## Mẹo tiết kiệm token

- Giao **một ô lộ trình mỗi phiên**; phiên ngắn ít sai hơn.
- Nói rõ file nào được sửa. AI đọc ít file hơn → rẻ hơn, ít phá hơn.
- Việc nặng suy nghĩ (thiết kế adapter, scheduler) → AI mạnh; việc lặp (thêm trang giao diện theo mẫu sẵn, viết test) → AI rẻ.
- Sau mỗi phiên của AI "rẻ", dùng prompt số 5 với AI mạnh để soát lại.
