"""Cô lập mọi dữ liệu vào tmp_path: test không bao giờ đụng data/, .local_private/, output/ thật."""
from __future__ import annotations

from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from omnicast import config, jobs
from omnicast.ai import providers
from omnicast.storage import db


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path / "data")
    monkeypatch.setattr(config, "PRIVATE_DIR", tmp_path / "private")
    monkeypatch.setattr(config, "OUTPUT_DIR", tmp_path / "output")
    monkeypatch.setattr(config, "WORKSPACE", tmp_path / "workspace")
    monkeypatch.setattr(config, "BRANDS_DIR", tmp_path / "data" / "brands")
    monkeypatch.setattr(config, "VOICES_DIR", tmp_path / "voices")
    monkeypatch.setattr(config, "ASSETS_DIR", tmp_path / "assets")
    monkeypatch.setattr(config, "SKILLS_DIR", tmp_path / "bundled_skills")
    monkeypatch.setattr(config, "BUNDLED_SKILLS", tmp_path / "bundled_skills")
    monkeypatch.setattr(config, "TTS_ENGINE", "mock")        # không nạp mô hình VieNeu / GPU khi test
    # Skill Claude của máy thật (~/.claude/skills) không được lọt vào test
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "home"))
    config.ensure_dirs()
    db.init()
    monkeypatch.setattr(jobs, "RUN_IN_THREAD", False)          # việc nền chạy ngay → test đọc kết quả liền

    # Test KHÔNG BAO GIỜ gọi AI thật (tốn gói Pro / hạn mức, cần mạng): không tự tìm claude/agy trên máy
    def no_agent(*a, **k):
        raise AssertionError("test gọi Claude Code thật — hãy giả lập")
    monkeypatch.setattr(providers, "run_claude_agent", no_agent)
    monkeypatch.setattr(providers, "find_claude_cli", lambda custom=None: custom if custom and Path(custom).is_file() else None)
    monkeypatch.setattr(providers, "find_agy_cli", lambda custom=None: custom if custom and Path(custom).is_file() else None)
    monkeypatch.setattr(providers, "_agy_models_cache", {})
    providers.save_config({"default": "mock"})                 # mặc định giả lập; test nào cần thì tự đổi

    # Test KHÔNG BAO GIỜ gọi mạng thật (không đăng thật lên Facebook/YouTube/TikTok): test nào cần thì dùng fixture `net`
    def no_network(*a, **k):
        raise AssertionError(f"test gọi mạng thật: {a[:1]} — hãy dùng fixture net")
    for name in ("get", "post", "put"):
        monkeypatch.setattr(httpx, name, no_network)
    from omnicast.platforms.mock import ADAPTER
    ADAPTER.published.clear(); ADAPTER.fail_next = ""
    return tmp_path


class FakeNet:
    """Giả lập API nền tảng: ``net.on("POST", "graph.facebook.com/.../feed", {"id": "1"})`` — khớp theo chuỗi con của URL.

    Mỗi luật có thể là dict (JSON, mã 200), (mã, dict), (mã, dict, headers) hoặc hàm(method, url, kw) → httpx.Response.
    ``net.calls`` ghi lại mọi lời gọi để kiểm tra.
    """

    def __init__(self):
        self.rules: list[tuple[str, str, object]] = []
        self.calls: list[tuple[str, str, dict]] = []

    def on(self, method: str, url_part: str, reply) -> FakeNet:
        self.rules.insert(0, (method.upper(), url_part, reply))     # luật thêm sau được ưu tiên
        return self

    def handle(self, method: str, url: str, **kw) -> httpx.Response:
        self.calls.append((method, url, kw))
        for m, part, reply in self.rules:
            if m == method and part in url:
                if callable(reply):
                    return reply(method, url, kw)
                if isinstance(reply, tuple):
                    code, body, *rest = reply
                    return httpx.Response(code, json=body, headers=rest[0] if rest else None,
                                          request=httpx.Request(method, url))
                return httpx.Response(200, json=reply, request=httpx.Request(method, url))
        raise AssertionError(f"Không có luật giả lập cho {method} {url}")

    def called(self, method: str, url_part: str) -> list[dict]:
        return [kw for m, u, kw in self.calls if m == method and url_part in u]


@pytest.fixture
def net(monkeypatch):
    fake = FakeNet()
    for name in ("get", "post", "put"):
        monkeypatch.setattr(httpx, name, lambda url, _m=name.upper(), **kw: fake.handle(_m, str(url), **kw))
    return fake


@pytest.fixture
def client():
    from omnicast.main import create_app
    with TestClient(create_app(run_scheduler=False)) as c:
        yield c
