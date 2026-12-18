"""Đọc phản hồi HTTP của Meta / Google / TikTok → dict, hoặc ``PlatformError`` với lý do tiếng Việt.

Chép từ ClipForge ``social/publish.py`` (``_json_response`` + bảng gợi ý lỗi), commit 545be41.
"""
from __future__ import annotations

import httpx

from omnicast.platforms.base import PlatformError

TIKTOK_HINTS = {   # mã lỗi TikTok hay gặp → hướng dẫn tiếng Việt
    "unaudited_client_can_only_post_to_private_accounts":
        "App chưa được TikTok audit chỉ đăng thẳng được khi tài khoản TikTok đang để RIÊNG TƯ "
        "(Cài đặt → Quyền riêng tư → Tài khoản riêng tư). Hoặc dùng chế độ gửi vào hộp nháp.",
    "scope_not_authorized": "Tài khoản chưa cấp quyền này — thêm scope trong app TikTok rồi kết nối TikTok lại.",
    "scope_permission_missed": "App TikTok chưa có scope cần thiết (vd video.publish) — thêm scope rồi kết nối lại.",
    "spam_risk_too_many_posts": "TikTok tạm chặn vì đăng quá nhiều trong ngày — thử lại sau.",
    "spam_risk_user_banned_from_posting": "Tài khoản đang bị TikTok hạn chế đăng bài.",
    "privacy_level_option_mismatch": "Mức riêng tư đã chọn không nằm trong lựa chọn TikTok cho phép tài khoản này.",
    "access_token_invalid": "Phiên đăng nhập TikTok hết hạn — vào Kết nối và kết nối TikTok lại.",
    "reached_active_user_cap": "App sandbox/chưa duyệt đã đạt giới hạn số người dùng.",
}

YOUTUBE_HINTS = {   # lý do lỗi YouTube hay gặp → hướng dẫn tiếng Việt
    "quotaExceeded": "Dự án Google đã hết hạn mức API trong ngày; hạn mức đặt lại lúc nửa đêm giờ Thái Bình Dương.",
    "uploadLimitExceeded": "Kênh đã đạt giới hạn số video được tải lên trong ngày; thử lại sau.",
    "youtubeSignupRequired": "Tài khoản Google này chưa có kênh YouTube; hãy tạo kênh rồi kết nối lại.",
    "accessNotConfigured": "Dự án Google chưa bật YouTube Data API v3; bật API rồi thử lại.",
    "insufficientPermissions": "Thiếu quyền tải video; vào Kết nối, kết nối YouTube lại và tick đủ các quyền.",
    "invalidTitle": "Tiêu đề video không hợp lệ.",
    "invalidDescription": "Mô tả video không hợp lệ.",
}


def json_response(response: httpx.Response, service: str) -> dict:
    if response.is_error:
        detail, code = "", ""
        try:                                   # TikTok/Meta/Google trả lý do lỗi trong body — đừng làm mất
            err = response.json().get("error") or {}
            if isinstance(err, str):           # Google OAuth: {"error": "invalid_grant", ...}
                err = {"code": err}
            code = str(err.get("code") or err.get("type") or "")
            reason = next((e.get("reason") for e in err.get("errors") or [] if e.get("reason")), "")
            code = reason or code
            detail = (TIKTOK_HINTS.get(code) or YOUTUBE_HINTS.get(reason) or err.get("error_user_msg")
                      or err.get("message") or code)
            # Meta: "Invalid parameter" quá chung chung → giữ mã phụ và fbtrace_id để tra cứu
            extra = [f"{k}={err[k]}" for k in ("error_subcode", "fbtrace_id") if err.get(k)]
            if extra:
                detail += f" ({', '.join(extra)})"
        except (ValueError, AttributeError):
            pass
        raise PlatformError(f"{service}: HTTP {response.status_code}" + (f" — {detail}" if detail else ""),
                            code=code or str(response.status_code))
    try:
        payload = response.json()
    except ValueError as exc:
        raise PlatformError(f"{service}: phản hồi không phải JSON") from exc
    if not isinstance(payload, dict):
        raise PlatformError(f"{service}: phản hồi không hợp lệ")
    err = payload.get("error")
    if err and not (isinstance(err, dict) and err.get("code") == "ok"):     # TikTok trả error.code = "ok" khi thành công
        code = str(err.get("code") or "") if isinstance(err, dict) else str(err)
        message = (TIKTOK_HINTS.get(code) or err.get("message") or code) if isinstance(err, dict) else str(err)
        raise PlatformError(f"{service}: {message}", code=code)
    return payload
