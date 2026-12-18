"""Nền tảng giả lập: không gọi mạng. Dùng cho test và để thử giao diện/luồng đăng khi chưa có tài khoản thật."""
from __future__ import annotations

import uuid

from omnicast.platforms import base


class MockAdapter:
    platform = "mock"
    connection_platform = "mock"
    capabilities = {"text", "image", "video"}
    app_fields: tuple[str, ...] = ()
    required_fields: tuple[str, ...] = ()

    def __init__(self) -> None:
        self.published: list[tuple[dict, base.PostRequest]] = []   # test đọc lại để kiểm tra
        self.fail_next: str = ""                                    # test đặt để giả lập lỗi nền tảng

    def oauth_url(self, app: dict, state: str, redirect_uri: str) -> tuple[str, dict]:
        return f"{redirect_uri}?code=mock-code&state={state}", {}

    def oauth_callback(self, app: dict, code: str, redirect_uri: str, extra: dict) -> base.ConnectionResult:
        if code != "mock-code": raise base.PlatformError("Mã đăng nhập giả lập không hợp lệ", code="bad_code")
        return base.ConnectionResult(
            account_name="Tài khoản thử", external_id="mock-user",
            channels=[base.ChannelInfo("mock", "mock-1", "Kênh thử 1", "@thu1"),
                      base.ChannelInfo("mock", "mock-2", "Kênh thử 2", "@thu2")],
            secret={"access_token": "mock-token"})

    def refresh_channels(self, auth: base.Auth) -> list[base.ChannelInfo]:
        return self.oauth_callback({}, "mock-code", "", {}).channels

    def publish(self, channel: dict, req: base.PostRequest, auth: base.Auth) -> base.PostResult:
        base.check_capability(self, req)
        if self.fail_next:
            message, self.fail_next = self.fail_next, ""
            raise base.PlatformError(message, code="mock_fail")
        if not req.caption and not req.media_path:
            raise base.PlatformError("Bài đăng trống: cần caption hoặc tệp media", code="empty")
        self.published.append((channel, req))
        post_id = f"mock-{uuid.uuid4().hex[:10]}"
        return base.PostResult(post_id, url=f"https://example.invalid/{channel['external_id']}/{post_id}")

    def fetch_metrics(self, channel: dict, auth: base.Auth, since: str) -> list[dict]:
        return []


ADAPTER = base.register(MockAdapter())
