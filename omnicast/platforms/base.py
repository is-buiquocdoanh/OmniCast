"""Giao diện chung cho mọi nền tảng (xem docs/adr/0003-adapter-nen-tang.md).

Phần còn lại của hệ thống chỉ gọi ``get_adapter(platform)`` — không gọi thẳng API Facebook/YouTube/TikTok.
Adapter không tự đọc bí mật: nó nhận ``Auth`` (thông tin app + token của MỘT kết nối) → hỗ trợ nhiều tài khoản tự nhiên.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Protocol, runtime_checkable

# Loại kênh hỗ trợ (cột channels.platform)
CHANNEL_PLATFORMS = ("facebook_page", "youtube_channel", "tiktok_account", "mock")

PLATFORM_LABELS = {
    "facebook_page": "Facebook Page",
    "youtube_channel": "Kênh YouTube",
    "tiktok_account": "Tài khoản TikTok",
    "mock": "Kênh thử (giả lập)",
}

# Loại bài theo nội dung: chữ (+ link), ảnh, video
POST_KINDS = ("text", "image", "video")


class PlatformError(Exception):
    """Lỗi từ nền tảng: ``message`` tiếng Việt cho người dùng, ``code``/``raw`` giữ lại để tra cứu."""

    def __init__(self, message: str, code: str = "", raw: dict | None = None):
        super().__init__(message)
        self.code = code
        self.raw = raw or {}


@dataclass
class ChannelInfo:
    platform: str
    external_id: str
    name: str = ""
    handle: str = ""
    avatar_url: str = ""


@dataclass
class ConnectionResult:
    account_name: str
    external_id: str
    channels: list[ChannelInfo] = field(default_factory=list)
    expires_at: str | None = None
    scopes: str = ""
    secret: dict = field(default_factory=dict)   # token — lưu vào storage/secrets, KHÔNG vào CSDL


@dataclass
class Auth:
    """Thông tin app của nền tảng + token của một kết nối. ``save(secret)`` ghi lại token sau khi làm mới."""
    app: dict
    secret: dict
    save: Callable[[dict], None] = lambda secret: None


@dataclass
class PostRequest:
    kind: str                     # "text" | "image" | "video"
    caption: str = ""
    title: str = ""
    media_path: str = ""          # đường dẫn file thật trên máy
    link: str = ""
    options: dict = field(default_factory=dict)   # privacy, mode (tiktok inbox|direct), confirmed, made_for_kids…


@dataclass
class PostResult:
    external_post_id: str
    url: str = ""
    status: str = "published"     # "published" | "processing" | "inbox" (TikTok hộp nháp)
    note: str = ""                # ghi chú cho người dùng (vd YouTube để private khác lựa chọn)
    raw: dict = field(default_factory=dict)


@runtime_checkable
class PlatformAdapter(Protocol):
    platform: str                 # loại kênh, vd "facebook_page"
    connection_platform: str      # loại kết nối (đăng nhập), vd "facebook"
    capabilities: set[str]        # tập con của POST_KINDS
    app_fields: tuple[str, ...]   # khoá cấu hình app (client id/secret…) người dùng nhập

    def oauth_url(self, app: dict, state: str, redirect_uri: str) -> tuple[str, dict]: ...
    def oauth_callback(self, app: dict, code: str, redirect_uri: str, extra: dict) -> ConnectionResult: ...
    def refresh_channels(self, auth: Auth) -> list[ChannelInfo]: ...
    def publish(self, channel: dict, req: PostRequest, auth: Auth) -> PostResult: ...
    def fetch_metrics(self, channel: dict, auth: Auth, since: str) -> list[dict]: ...


REGISTRY: dict[str, PlatformAdapter] = {}


def register(adapter: PlatformAdapter) -> PlatformAdapter:
    REGISTRY[adapter.platform] = adapter
    return adapter


def get_adapter(platform: str) -> PlatformAdapter:
    if platform not in REGISTRY:
        raise PlatformError(f"Chưa hỗ trợ đăng lên nền tảng: {PLATFORM_LABELS.get(platform, platform)}", code="unsupported")
    return REGISTRY[platform]


def adapter_for_connection(connection_platform: str) -> PlatformAdapter:
    for adapter in REGISTRY.values():
        if adapter.connection_platform == connection_platform:
            return adapter
    raise PlatformError(f"Nền tảng không hợp lệ: {connection_platform}", code="unsupported")


def check_capability(adapter: PlatformAdapter, req: PostRequest) -> None:
    if req.kind not in adapter.capabilities:
        label = PLATFORM_LABELS.get(adapter.platform, adapter.platform)
        kind = {"text": "bài viết chữ", "image": "bài ảnh", "video": "video"}.get(req.kind, req.kind)
        raise PlatformError(f"{label} không nhận {kind} qua API", code="unsupported_kind")
