"""Chép từ ClipForge (commit 545be41). Đọc JSON từ AI: chịu lỗi nhỏ, ép Ollama trả JSON, lưu câu trả lời hỏng, gợi ý đổi AI."""
import io
import json

import pytest

from omnicast import config
from omnicast.ai import providers


def test_parse_json_tolerates_small_mistakes():
    assert providers.parse_json('<think>nghĩ…</think>\n```json\n{"a": [1, 2,],}\n```') == {"a": [1, 2]}
    assert providers.parse_json('Đây:\n{"t": "dòng 1\ndòng 2"} xong') == {"t": "dòng 1\ndòng 2"}   # xuống dòng thật
    with pytest.raises(providers.AIError, match="lỗi cú pháp"):
        providers.parse_json('{"a": "thiếu ngoặc" "b": 1}')


def _fake_ollama(monkeypatch, reply, done="stop"):
    sent = {}

    def urlopen(req, timeout=0):
        sent.update(json.loads(req.data))
        return io.BytesIO(json.dumps({"message": {"content": reply}, "done_reason": done}).encode())
    monkeypatch.setattr(providers.urllib.request, "urlopen", urlopen)
    providers.save_config({"default": "ollama"})
    return sent


def test_complete_json_forces_json_format_on_ollama(monkeypatch):
    sent = _fake_ollama(monkeypatch, '{"ok": true}')
    assert providers.complete_json("p", "s") == {"ok": True}
    assert sent["format"] == "json"
    sent.clear()
    providers.complete("p", "s")
    assert "format" not in sent


def test_bad_json_is_saved_and_suggests_claude_code(monkeypatch):
    _fake_ollama(monkeypatch, '{"title": "x" "scenes": []}')
    with pytest.raises(providers.AIError, match="Claude Code"):
        providers.complete_json("p", "s")
    assert (config.log_dir() / "ai_bad_json.txt").read_text(encoding="utf-8") == '{"title": "x" "scenes": []}'


def test_ollama_truncated_answer_is_reported(monkeypatch):
    _fake_ollama(monkeypatch, '{"title": "x", "sce', done="length")
    with pytest.raises(providers.AIError, match="bị cắt"):
        providers.complete_json("p", "s")


def test_api_key_never_returned_and_blank_keeps_old(client):
    r = client.put("/api/ai", json={"claude": {"api_key": "sk-ant-bimat-123", "model": "claude-sonnet-5-5"}})
    assert r.status_code == 200 and "sk-ant-bimat-123" not in r.text
    assert r.json()["providers"]["claude"]["ready"] is True
    client.put("/api/ai", json={"claude": {"api_key": "", "model": "claude-opus-5-5"}})    # ô key trống = giữ key cũ
    assert providers.load_config()["claude"]["api_key"] == "sk-ant-bimat-123"
    assert "sk-ant-bimat-123" not in client.get("/api/ai").text
    from omnicast.storage import secrets
    assert secrets.store().is_relative_to(config.PRIVATE_DIR)


def test_ai_test_endpoint_reports_errors(client):
    assert client.post("/api/ai/test", json={"provider": "mock"}).json()["ok"] is True
    r = client.post("/api/ai/test", json={"provider": "claude"}).json()                    # chưa có key
    assert r["ok"] is False and "API key" in r["error"]
