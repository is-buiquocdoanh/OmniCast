"""Chép từ ClipForge (commit 545be41). Antigravity (agy): gọi không tương tác, khoá công cụ, đọc kết quả stream-json, lỗi rõ ràng (giả lập, không gọi thật)."""
import json
import subprocess

import pytest

from omnicast.ai import providers


def _out(result: dict) -> str:
    lines = [{"event": "init", "conversation_id": "c1", "init": {"tools": ["write_file"]}},
             {"event": "step_update", "step_update": {"text_delta": "x"}},
             {"event": "result", "result": result}]
    return "\n".join(json.dumps(x, ensure_ascii=False) for x in lines) + "\n"


@pytest.fixture
def agy(tmp_path, monkeypatch):
    exe = tmp_path / "agy.exe"; exe.write_text("")
    providers.save_config({"default": "antigravity", "antigravity": {"path": str(exe), "model": "gemini-4-neon-high"}})
    state = {"result": {"status": "SUCCESS", "response": "Xin chào\n"}, "stderr": "", "code": 0}

    def fake_run(args, **kw):
        if args[1:] == ["models"]:
            state["models_calls"] = state.get("models_calls", 0) + 1
            return subprocess.CompletedProcess(args, 0, "\x1b[2KFetching...\ngemini-4-neon-high\tGemini 4 Neon (High)\n"
                                               "claude-opus-5-5-high\tClaude Opus 5.5 (High)\n", "")
        state.update(args=args, kw=kw)
        return subprocess.CompletedProcess(args, state["code"], _out(state["result"]), state["stderr"])
    monkeypatch.setattr(providers.subprocess, "run", fake_run)
    return state


def test_calls_agy_locked_down_with_prompt_on_stdin(agy):
    assert providers.complete("chào " * 20000, system="Bạn là biên tập viên.") == "Xin chào\n"
    a, kw = agy["args"], agy["kw"]
    assert a[a.index("--model") + 1] == "gemini-4-neon-high"
    assert a[a.index("--input-format") + 1] == "stream-json" and "--sandbox" in a and "--disable-slash-commands" in a
    assert "-p" not in a and "--dangerously-skip-permissions" not in a
    deny = json.loads(a[a.index("--settings") + 1])["permissions"]["deny"]
    assert {"write_file(*)", "read_file(*)", "command(*)", "read_url(*)"} <= set(deny)
    msg = json.loads(kw["input"])                       # prompt dài đi qua stdin, không qua dòng lệnh
    assert msg["event"] == "user" and msg["message"]["role"] == "user"
    assert msg["message"]["content"].startswith("<system>\nBạn là biên tập viên.") and "chào chào" in msg["message"]["content"]
    assert "omnicast_agy_" in str(kw["cwd"])            # thư mục tạm ngoài dự án (không nạp AGENTS.md)


def test_web_allows_reading_urls_only(agy):
    providers.complete("x", web=True)
    deny = json.loads(agy["args"][agy["args"].index("--settings") + 1])["permissions"]["deny"]
    assert "read_url(*)" not in deny and "write_file(*)" in deny and "command(*)" in deny
    assert providers.has_web("antigravity") and providers.has_web("claude_code") and not providers.has_web("ollama")


def test_default_model_omits_flag(agy):
    providers.save_config({"antigravity": {"model": ""}})
    providers.complete("x")
    assert "--model" not in agy["args"]


@pytest.mark.parametrize("result,stderr,match", [
    ({"status": "ERROR", "response": "", "error": "Print mode: not authenticated"}, "", "chưa đăng nhập"),
    ({"status": "ERROR", "response": "", "error": "RESOURCE_EXHAUSTED: quota exceeded"}, "", "hết hạn mức"),
    ({"status": "SUCCESS", "response": "", "denied_actions": [{"action": "command"}]}, "", "công cụ bị chặn"),
    ({"status": "ERROR", "response": "", "error": "boom"}, "", "Antigravity lỗi"),
])
def test_errors_are_explained(agy, result, stderr, match):
    agy.update(result=result, stderr=stderr)
    with pytest.raises(providers.AIError, match=match):
        providers.complete("x")


def test_invalid_model_from_stderr(agy, monkeypatch):
    monkeypatch.setattr(providers.subprocess, "run", lambda args, **kw: subprocess.CompletedProcess(
        args, 1, "", 'error: invalid model selection (--model "x"): model x is not recognized as a known model'))
    with pytest.raises(providers.AIError, match="không có model này"):
        providers.complete("x")


def test_status_lists_models_once_and_saves_config(agy, client):
    st = providers.public_status()["providers"]["antigravity"]
    assert st["ready"] and st["models"] == ["gemini-4-neon-high", "claude-opus-5-5-high"]
    assert st["model_names"]["claude-opus-5-5-high"] == "Claude Opus 5.5 (High)"
    providers.public_status()
    assert agy["models_calls"] == 1                      # nhớ danh sách, không gọi agy mỗi lần tải trang
    r = client.put("/api/ai", json={"antigravity": {"model": "claude-opus-5-5-high", "path": ""}})
    assert r.status_code == 200 and r.json()["providers"]["antigravity"]["model"] == "claude-opus-5-5-high"
