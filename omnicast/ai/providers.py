"""Gọi mô hình AI qua một giao diện chung: Claude API, Claude Code (gói Pro/Max), Antigravity (tài khoản Google),
OpenAI (và dịch vụ tương thích), Ollama, mock.

Chép từ ClipForge ``studio/ai/providers.py`` (commit 545be41), giữ nguyên cách xử lý lỗi đã kiểm chứng.

Cấu hình lưu trong ``.local_private/secrets.json`` dưới khoá ``ai``:
``{"default": "claude", "claude": {"api_key", "model"}, "claude_code": {"path", "model"},
"antigravity": {"path", "model"}, "openai": {"api_key", "model", "base_url"}, "ollama": {"host", "model"}}``
"""
from __future__ import annotations

import json
import logging
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from omnicast import config
from omnicast.storage import secrets

log = logging.getLogger("omnicast.ai")

PROVIDERS = {
    "claude": {"name": "Claude (Anthropic)", "default_model": "claude-opus-5-5",
               "models": ["claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5", "claude-fable-5-1"]},
    "claude_code": {"name": "Claude Code (gói Pro/Max)", "default_model": "claude-sonnet-5-5",
                    "models": ["claude-sonnet-5-5", "claude-opus-5-5", "claude-haiku-5-5"]},
    # model "" = để Antigravity tự chọn; danh sách thật lấy bằng `agy models` (xem antigravity_models)
    "antigravity": {"name": "Antigravity (tài khoản Google)", "default_model": "", "models": []},
    "openai": {"name": "OpenAI / tương thích OpenAI", "default_model": "gpt-5", "models": []},
    "ollama": {"name": "Ollama (chạy trên máy, miễn phí)", "default_model": "qwen3:8b", "models": []},
    "mock": {"name": "Giả lập (chạy thử, không gọi AI)", "default_model": "mock", "models": ["mock"]},
}

WEB_PROVIDERS = {"claude_code", "antigravity"}     # tự tra web được khi viết kịch bản


def has_web(provider: str) -> bool:
    return provider in WEB_PROVIDERS


class AIError(RuntimeError):
    pass


@dataclass
class Choice:
    provider: str
    model: str


# ── Cấu hình ───────────────────────────────────────────────────────────────────
def load_config() -> dict:
    data = secrets.read()
    ai = dict(data.get("ai") or {})
    ai.setdefault("default", "claude")
    return ai


def save_config(changes: dict) -> dict:
    """Gộp thay đổi; ô để trống thì giữ giá trị cũ (để không phải nhập lại API key)."""
    data = secrets.read()
    ai = load_config()
    for name in ("claude", "claude_code", "antigravity", "openai", "ollama"):
        incoming = changes.get(name) or {}
        current = dict(ai.get(name) or {})
        for key, value in incoming.items():
            if value is None:
                continue
            value = str(value).strip()
            if value or key != "api_key":
                current[key] = value
        ai[name] = current
    if changes.get("default") in PROVIDERS:
        ai["default"] = changes["default"]
    data["ai"] = ai
    secrets.write(data)
    return public_status()


def public_status() -> dict:
    """Trạng thái cho giao diện — không bao giờ trả API key."""
    ai = load_config()
    out = {"default": ai.get("default", "claude"), "providers": {}}
    for name, meta in PROVIDERS.items():
        cfg = ai.get(name) or {}
        cli = (find_claude_cli(cfg.get("path")) if name == "claude_code"
               else find_agy_cli(cfg.get("path")) if name == "antigravity" else None)
        ready = {"claude": bool(cfg.get("api_key")), "openai": bool(cfg.get("api_key")),
                 "claude_code": bool(cli), "antigravity": bool(cli), "ollama": True, "mock": True}[name]
        info = {"name": meta["name"], "ready": ready, "models": meta["models"],
                "model": cfg.get("model") or meta["default_model"],
                "base_url": cfg.get("base_url", "") if name == "openai" else None,
                "host": cfg.get("host", "") if name == "ollama" else None, "cli": cli}
        if name == "antigravity" and cli:
            found = antigravity_models(cli)
            info["models"] = [m["id"] for m in found]
            info["model_names"] = {m["id"]: m["name"] for m in found}
        out["providers"][name] = info
    return out


def resolve(provider: str | None = None, model: str | None = None) -> Choice:
    ai = load_config()
    provider = provider or ai.get("default") or "claude"
    if provider not in PROVIDERS:
        raise AIError(f"Nhà cung cấp AI không hợp lệ: {provider}")
    model = model or (ai.get(provider) or {}).get("model") or PROVIDERS[provider]["default_model"]
    return Choice(provider, model)


# ── Gọi mô hình ────────────────────────────────────────────────────────────────
def complete(prompt: str, system: str = "", provider: str | None = None, model: str | None = None,
             max_tokens: int = 16000, web: bool = False, json_mode: bool = False) -> str:
    """Gửi một yêu cầu, trả về văn bản. Lỗi được chuẩn hoá thành ``AIError`` với thông báo tiếng Việt."""
    choice = resolve(provider, model)
    cfg = load_config().get(choice.provider) or {}
    fn = {"claude": _claude, "claude_code": _claude_code, "antigravity": _antigravity, "openai": _openai, "ollama": _ollama,
          "mock": _mock}[choice.provider]
    log.info("Gọi AI %s/%s", choice.provider, choice.model)
    if choice.provider == "claude_code":          # Claude Code / Antigravity dùng được công cụ tra web
        return _claude_code(prompt, system, choice.model, cfg, max_tokens, web=web)
    if choice.provider == "antigravity":
        return _antigravity(prompt, system, choice.model, cfg, max_tokens, web=web)
    if choice.provider == "ollama":               # model nhỏ hay viết JSON sai → ép Ollama trả JSON hợp lệ
        return _ollama(prompt, system, choice.model, cfg, max_tokens, json_mode=json_mode)
    return fn(prompt, system, choice.model, cfg, max_tokens)


def complete_json(prompt: str, system: str = "", **kw: Any) -> dict:
    """Như ``complete`` nhưng đọc JSON object trong câu trả lời (chịu được ```json … ``` bao quanh)."""
    text = complete(prompt, system, json_mode=True, **kw)
    try:
        return parse_json(text)
    except AIError as exc:
        _dump_bad(text)
        if resolve(kw.get("provider"), kw.get("model")).provider == "ollama":
            raise AIError(f"{exc} Model chạy trên máy (Ollama) hay viết sai JSON với kịch bản dài — nên chọn Claude Code "
                          "(gói Pro/Max) ở ô AI.") from exc
        raise


def _dump_bad(text: str) -> None:
    """Giữ nguyên văn câu trả lời hỏng gần nhất để tra lỗi (data/logs/ai_bad_json.txt)."""
    try:
        config.log_dir().mkdir(parents=True, exist_ok=True)
        (config.log_dir() / "ai_bad_json.txt").write_text(text, encoding="utf-8")
        log.warning("AI trả JSON hỏng (%d ký tự), đã lưu %s", len(text), config.log_dir() / "ai_bad_json.txt")
    except OSError:
        pass


def _loads(text: str) -> Any:
    """json.loads dễ tính: cho phép xuống dòng thật trong chuỗi; thử bỏ dấu phẩy thừa trước } ]."""
    try:
        return json.loads(text, strict=False)
    except json.JSONDecodeError:
        return json.loads(re.sub(r",\s*([}\]])", r"\1", text), strict=False)


def parse_json(text: str) -> dict:
    text = re.sub(r"<think>.*?</think>", "", text, flags=re.S)          # model suy luận (qwen3…) in kèm phần nghĩ
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip(), flags=re.I)
    try:
        data = _loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start < 0 or end <= start:
            raise AIError("AI không trả về JSON hợp lệ.") from None
        try:
            data = _loads(text[start:end + 1])
        except json.JSONDecodeError as exc:
            raise AIError(f"AI trả về JSON bị lỗi cú pháp ({exc.msg}, dòng {exc.lineno}).") from exc
    if not isinstance(data, dict):
        raise AIError("AI trả về dữ liệu không đúng cấu trúc.")
    return data


def _claude(prompt: str, system: str, model: str, cfg: dict, max_tokens: int) -> str:
    import anthropic
    if not cfg.get("api_key"):
        raise AIError("Chưa nhập Claude API key (Cài đặt AI).")
    client = anthropic.Anthropic(api_key=cfg["api_key"], timeout=600, max_retries=3)
    kwargs: dict[str, Any] = {"model": model, "max_tokens": max_tokens,
                              "messages": [{"role": "user", "content": prompt}]}
    if system:
        kwargs["system"] = system
    try:
        # Opus 5.5 / Sonnet 5.5 / Fable 5.1: bật fallback phía server khi bị bộ lọc an toàn từ chối nhầm
        if model in ("claude-opus-5-5", "claude-sonnet-5-5", "claude-fable-5-1"):
            with client.beta.messages.stream(**kwargs, betas=["server-side-fallback-2026-07-01"],
                                             fallbacks="default") as stream:
                msg = stream.get_final_message()
        else:
            with client.messages.stream(**kwargs) as stream:
                msg = stream.get_final_message()
    except anthropic.AuthenticationError as exc:
        raise AIError("Claude API key không hợp lệ.") from exc
    except anthropic.NotFoundError as exc:
        raise AIError(f"Không tìm thấy model Claude '{model}'.") from exc
    except anthropic.RateLimitError as exc:
        raise AIError("Claude đang giới hạn tần suất (429). Hệ thống sẽ thử lại ở lượt sau.") from exc
    except anthropic.APIStatusError as exc:
        raise AIError(f"Claude API lỗi {exc.status_code}: {exc.message}") from exc
    except anthropic.APIConnectionError as exc:
        raise AIError("Không kết nối được Claude API (kiểm tra mạng).") from exc
    if msg.stop_reason == "refusal":
        raise AIError("Claude từ chối yêu cầu này.")
    if msg.stop_reason == "max_tokens":
        raise AIError("Câu trả lời của Claude bị cắt vì vượt giới hạn độ dài.")
    return "".join(b.text for b in msg.content if b.type == "text")


def find_claude_cli(custom: str | None = None) -> str | None:
    """Đường dẫn ``claude`` (Claude Code CLI): cấu hình → PATH → bản đi kèm extension VS Code → ~/.local/bin."""
    if custom and Path(custom).is_file():
        return custom
    found = shutil.which("claude")
    if found:
        return found
    exe = "claude.exe" if os.name == "nt" else "claude"
    bundled = sorted(Path.home().glob(f".vscode/extensions/anthropic.claude-code-*/resources/native-binary/{exe}"),
                     key=lambda x: x.stat().st_mtime, reverse=True)
    if bundled:
        return str(bundled[0])
    local = Path.home() / ".local" / "bin" / exe
    return str(local) if local.is_file() else None


def _claude_code(prompt: str, system: str, model: str, cfg: dict, max_tokens: int, web: bool = False) -> str:
    """Gọi qua Claude Code ở chế độ không tương tác (``claude -p``), dùng tài khoản claude.ai đang đăng nhập.

    Tắt mọi công cụ (chỉ sinh chữ), chạy trong thư mục trống để không nạp CLAUDE.md của dự án, và bỏ
    ANTHROPIC_API_KEY khỏi môi trường để chắc chắn tính vào gói Pro/Max chứ không phải API.
    """
    exe = find_claude_cli(cfg.get("path"))
    if not exe:
        raise AIError("Không tìm thấy Claude Code (lệnh claude). Cài Claude Code hoặc nhập đường dẫn trong Cài đặt AI.")
    workdir = config.DATA_DIR / "claude_code_cwd"
    workdir.mkdir(parents=True, exist_ok=True)
    tools = ["WebSearch", "WebFetch"] if web else []
    args = [exe, "-p", "--output-format", "json", "--tools", ",".join(tools), "--strict-mcp-config",
            "--no-session-persistence", "--model", model]
    if tools:                                     # cho phép sẵn (chế độ -p không hỏi quyền được)
        args += ["--allowedTools", *tools]
    if system:
        args += ["--system-prompt", system]
    env = {k: v for k, v in os.environ.items() if k not in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")}
    try:
        r = subprocess.run(args, input=prompt, capture_output=True, text=True, encoding="utf-8", errors="replace",
                           cwd=workdir, env=env, timeout=900,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))   # không bật cửa sổ console
    except subprocess.TimeoutExpired as exc:
        raise AIError("Claude Code không trả lời sau 15 phút.") from exc
    try:
        data = json.loads(r.stdout)
    except json.JSONDecodeError:
        _cli_failed(r.returncode, r.stderr or r.stdout)
    return _cc_result(data)


def _cli_failed(code: int | None, output: str):
    detail = (output or "").strip()[-400:]
    if "login" in detail.lower() or "auth" in detail.lower():
        raise AIError("Claude Code chưa đăng nhập — mở terminal chạy `claude` rồi /login bằng tài khoản Pro.") from None
    raise AIError(f"Claude Code lỗi (mã {code}): {detail}") from None


def run_claude_agent(prompt: str, cwd: Path, tools: list[str], allowed: list[str], model: str | None = None,
                     system: str = "", timeout: int = 2400, env_extra: dict | None = None,
                     permission_mode: str = "acceptEdits", on_tool=lambda name, inp: None) -> str:
    """Chạy Claude Code như một tác tử CÓ công cụ (sửa file, chạy lệnh được phép) trong thư mục ``cwd``.

    Chỉ những lệnh trong ``allowed`` chạy được (chế độ -p không hỏi quyền → lệnh khác bị từ chối). Sự kiện dùng công
    cụ được báo qua ``on_tool`` để hiện tiến độ. Trả về câu trả lời cuối của Claude.
    """
    cfg = load_config().get("claude_code") or {}
    exe = find_claude_cli(cfg.get("path"))
    if not exe:
        raise AIError("Không tìm thấy Claude Code (lệnh claude). Cài Claude Code hoặc nhập đường dẫn trong Cài đặt AI.")
    args = [exe, "-p", "--output-format", "stream-json", "--verbose", "--tools", ",".join(tools),
            "--allowedTools", *allowed, "--permission-mode", permission_mode,
            "--strict-mcp-config", "--no-session-persistence",
            "--model", model or cfg.get("model") or PROVIDERS["claude_code"]["default_model"]]
    if system:
        args += ["--append-system-prompt", system]
    env = {k: v for k, v in os.environ.items() if k not in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")}
    env.update(env_extra or {})
    p = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                         encoding="utf-8", errors="replace", cwd=cwd, env=env,
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    timer = threading.Timer(timeout, p.kill)
    timer.start()
    err: list[str] = []
    threading.Thread(target=lambda: err.extend(p.stderr), daemon=True).start()
    start, result, tail = time.monotonic(), None, []
    try:
        p.stdin.write(prompt)
        p.stdin.close()
        for line in p.stdout:
            tail = (tail + [line])[-5:]
            try:
                ev = json.loads(line)
            except json.JSONDecodeError:
                continue
            if ev.get("type") == "assistant":
                for block in (ev.get("message") or {}).get("content") or []:
                    if block.get("type") == "tool_use":
                        try:
                            on_tool(block.get("name", ""), block.get("input") or {})
                        except Exception:   # noqa: BLE001 — báo tiến độ hỏng không được làm hỏng việc
                            log.exception("on_tool lỗi")
            elif ev.get("type") == "result":
                result = ev
        p.wait()
    finally:
        timer.cancel()
    if result is None:
        if time.monotonic() - start >= timeout - 1:
            raise AIError(f"Claude Code chưa làm xong sau {timeout // 60} phút.")
        _cli_failed(p.returncode, "".join(err) or "".join(tail))
    return _cc_result(result)


def _cc_result(data: dict) -> str:
    if data.get("is_error") or data.get("subtype") != "success":
        msg = str(data.get("result") or data.get("api_error_status") or data.get("subtype") or "lỗi không rõ")
        if re.search(r"usage limit|rate.?limit|limit reached|quota", msg, re.I):
            raise AIError("Đã hết hạn mức của gói Claude Pro trong khung giờ này — sẽ thử lại ở lượt sau.")
        raise AIError(f"Claude Code báo lỗi: {msg[:400]}")
    if data.get("stop_reason") == "max_tokens":
        raise AIError("Câu trả lời của Claude bị cắt vì vượt giới hạn độ dài.")
    return str(data.get("result") or "")


# ── Antigravity (agy) ─────────────────────────────────────────────────────────
# agy chạy bằng tài khoản Google đã đăng nhập trong extension Antigravity. Nó là một tác tử có công cụ (ghi file,
# chạy lệnh, trình duyệt…) và theo chế độ "tự duyệt" người dùng đặt trong Antigravity — kể cả ghi file NGOÀI thư mục
# làm việc. Vì vậy mỗi lần gọi đều cấm hết qua --settings (luật deny), chạy trong thư mục tạm trống ngoài dự án
# (không nạp AGENTS.md), chỉ chừa tra web. Prompt đi qua stdin (stream-json) vì dòng lệnh Windows ~32 nghìn ký tự.
AGY_DENY = ["write_file(*)", "read_file(*)", "command(*)", "mcp(*)", "execute_url(*)", "download_url(*)",
            "unsandboxed(*)", "read_url(*)"]
_agy_models_cache: dict[str, tuple[float, list[dict]]] = {}
_agy_lock = threading.Lock()


def find_agy_cli(custom: str | None = None) -> str | None:
    """Đường dẫn ``agy`` (CLI của Antigravity): cấu hình → PATH → ~/.gemini/bin (extension tự tải về đây)."""
    if custom and Path(custom).is_file():
        return custom
    found = shutil.which("agy")
    if found:
        return found
    exe = Path.home() / ".gemini" / "bin" / ("agy.exe" if os.name == "nt" else "agy")
    return str(exe) if exe.is_file() else None


def antigravity_models(exe: str) -> list[dict]:
    """``agy models`` → [{"id", "name"}], nhớ 1 giờ (mỗi lần gọi mất ~2 giây). Lỗi thì trả danh sách rỗng."""
    with _agy_lock:
        hit = _agy_models_cache.get(exe)
        if hit and time.monotonic() - hit[0] < 3600:
            return hit[1]
    models: list[dict] = []
    try:
        r = subprocess.run([exe, "models"], capture_output=True, text=True, encoding="utf-8", errors="replace",
                           timeout=60, stdin=subprocess.DEVNULL,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        for line in r.stdout.splitlines():
            line = re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", line).strip()   # bỏ mã màu/vòng xoay của terminal
            if "\t" in line:
                mid, name = (x.strip() for x in line.split("\t", 1))
                if re.fullmatch(r"[\w.-]+", mid):
                    models.append({"id": mid, "name": name})
    except (OSError, subprocess.TimeoutExpired):
        log.warning("Không lấy được danh sách model Antigravity", exc_info=True)
    if models:
        with _agy_lock:
            _agy_models_cache[exe] = (time.monotonic(), models)
    return models


def _antigravity(prompt: str, system: str, model: str, cfg: dict, max_tokens: int, web: bool = False) -> str:
    """Gọi ``agy`` ở chế độ không tương tác, chỉ sinh chữ (agy không có ``--system-prompt`` nên ghép vào đầu prompt)."""
    exe = find_agy_cli(cfg.get("path"))
    if not exe:
        raise AIError("Không tìm thấy Antigravity CLI (agy). Cài extension Antigravity trong VS Code và đăng nhập "
                      "Google, hoặc nhập đường dẫn agy trong Cài đặt AI.")
    deny = [d for d in AGY_DENY if not (web and d == "read_url(*)")]   # có tra web thì cho đọc trang kết quả
    settings = {"permissions": {"deny": deny}, "allowNonWorkspaceAccess": False, "enableTerminalSandbox": True}
    args = [exe, "--settings", json.dumps(settings), "--sandbox", "--disable-slash-commands",
            "--input-format", "stream-json", "--output-format", "stream-json"]
    if model:
        args += ["--model", model]
    rules = ("Chỉ trả lời bằng văn bản. KHÔNG tạo/sửa/đọc file, KHÔNG chạy lệnh"
             + (", chỉ được tra web." if web else ", KHÔNG tra web."))
    text = f"<system>\n{system}\n\n{rules}\n</system>\n\n{prompt}" if system else f"<system>{rules}</system>\n\n{prompt}"
    line = json.dumps({"event": "user", "message": {"role": "user", "content": text}}, ensure_ascii=False)
    workdir = tempfile.mkdtemp(prefix="omnicast_agy_")      # trống, ngoài dự án; xoá sau mỗi lần
    try:
        r = subprocess.run(args, input=line + "\n", capture_output=True, text=True, encoding="utf-8",
                           errors="replace", cwd=workdir, timeout=900,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except subprocess.TimeoutExpired as exc:
        raise AIError("Antigravity không trả lời sau 15 phút.") from exc
    finally:
        shutil.rmtree(workdir, ignore_errors=True)
    result = None
    for out_line in (r.stdout or "").splitlines():
        try:
            ev = json.loads(out_line)
        except json.JSONDecodeError:
            continue
        if isinstance(ev, dict) and ev.get("event") == "result":
            result = ev.get("result") or {}
    return _agy_result(result, r.returncode, f"{r.stderr or ''}\n{r.stdout or ''}")


def _agy_result(result: dict | None, code: int | None, output: str) -> str:
    if result and result.get("status") == "SUCCESS" and str(result.get("response") or "").strip():
        return str(result["response"])
    msg = str((result or {}).get("error") or "").strip() or output.strip()[-400:]
    low = msg.lower()
    if "invalid model" in low or "not recognized as a known model" in low:
        raise AIError("Antigravity không có model này — chọn lại model trong Cài đặt AI.") from None
    if re.search(r"not authenticated|unauthenticated|sign.?in|log.?in", low):
        raise AIError("Antigravity chưa đăng nhập — mở Antigravity trong VS Code và đăng nhập tài khoản Google.") from None
    if re.search(r"quota|rate.?limit|resource.?exhausted|usage limit|too many requests|\b429\b", low):
        raise AIError("Đã hết hạn mức Antigravity trong khung giờ này — sẽ thử lại ở lượt sau.") from None
    if result and result.get("status") == "SUCCESS":
        hint = " (nó định dùng công cụ bị chặn)" if result.get("denied_actions") else ""
        raise AIError(f"Antigravity không trả lời gì{hint}.") from None
    raise AIError(f"Antigravity lỗi (mã {code}): {msg[:400]}") from None


def _openai(prompt: str, system: str, model: str, cfg: dict, max_tokens: int) -> str:
    import openai
    if not cfg.get("api_key"):
        raise AIError("Chưa nhập OpenAI API key (Cài đặt AI).")
    client = openai.OpenAI(api_key=cfg["api_key"], base_url=cfg.get("base_url") or None, timeout=600, max_retries=3)
    messages = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": prompt}]
    try:
        resp = client.chat.completions.create(model=model, messages=messages, max_completion_tokens=max_tokens)
    except openai.AuthenticationError as exc:
        raise AIError("OpenAI API key không hợp lệ.") from exc
    except openai.APIStatusError as exc:
        raise AIError(f"OpenAI API lỗi {exc.status_code}: {exc.message}") from exc
    except openai.APIConnectionError as exc:
        raise AIError("Không kết nối được OpenAI API (kiểm tra mạng / base URL).") from exc
    choice = resp.choices[0]
    if choice.finish_reason == "length":
        raise AIError("Câu trả lời bị cắt vì vượt giới hạn độ dài.")
    return choice.message.content or ""


def _ollama(prompt: str, system: str, model: str, cfg: dict, max_tokens: int, json_mode: bool = False) -> str:
    host = (cfg.get("host") or "http://127.0.0.1:11434").rstrip("/")
    body = {"model": model, "stream": False, "think": False, "options": {"num_ctx": 16384},
            "messages": ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": prompt}]}
    if json_mode:
        body["format"] = "json"                   # Ollama ràng buộc đầu ra là JSON hợp lệ
    req = urllib.request.Request(host + "/api/chat", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=900) as r:
            data = json.load(r)
    except urllib.error.HTTPError as exc:
        raise AIError(f"Ollama lỗi {exc.code}: {exc.read().decode(errors='replace')[:200]}") from exc
    except urllib.error.URLError as exc:
        raise AIError("Không kết nối được Ollama — hãy mở ứng dụng Ollama.") from exc
    if data.get("done_reason") == "length":
        raise AIError("Câu trả lời của Ollama bị cắt vì vượt giới hạn ngữ cảnh của model — nên dùng Claude Code cho việc này.")
    return data["message"]["content"]


def _mock(prompt: str, system: str, model: str, cfg: dict, max_tokens: int) -> str:
    """Dữ liệu mẫu hợp lệ để chạy thử toàn bộ quy trình mà không tốn tiền gọi AI.

    Nhận dạng loại yêu cầu theo khoá JSON mà prompt đòi (``"ideas"``, ``"cues"`` = video, ``"variants"``, còn lại là bài viết) và nhắc lại
    tên thương hiệu / chủ đề lấy từ prompt để người thử thấy nội dung đúng thương hiệu.
    """
    def grab(label: str, default: str) -> str:
        m = re.search(rf"^{label}:\s*(.+)$", prompt, re.M)
        return m.group(1).strip() if m else default

    brand, topic = grab("Thương hiệu", "Thương hiệu thử"), grab("CHỦ ĐỀ", "Chủ đề thử")
    if '"ideas"' in prompt:
        import random
        n = int(grab("SỐ Ý TƯỞNG", "5") or 5)
        subjects = [t.strip() for t in grab("Chủ đề chính của kênh", brand).split(";") if t.strip()]
        # Nhãn không chung từ khoá với nhau → bộ chống trùng không loại nhầm; chủ đề kênh để ở "angle"
        labels = ["Sai lầm phổ biến", "Mẹo nhanh", "Chuyện hậu trường", "Con số bất ngờ", "Hỏi đáp", "Xu hướng mới",
                  "Bí quyết cho người mới", "Hiểu lầm thường gặp", "Thử thách 7 ngày", "Top 3 công cụ", "Trước và sau",
                  "Danh sách kiểm tra", "Câu hỏi khó", "Bài học thất bại", "Góc chuyên gia", "Phỏng vấn nhanh"]
        return json.dumps({"ideas": [
            {"title": f"{label} (mẫu)", "angle": f"Áp dụng cho: {random.choice(subjects)}", "hook": "Bạn có biết…?",
             "why": "Dữ liệu giả lập."} for label in random.sample(labels, min(n, len(labels)))]}, ensure_ascii=False)
    if '"cues"' in prompt and '"scenes"' in prompt:     # gói tiền kỳ video (content/video_plan.py)
        dur = max(6, min(int(grab("Thời lượng mục tiêu", "20").split()[0] or 20), 180))
        lines = [f"{topic}: bạn đã biết chưa?", f"Đây là video mẫu của {brand}.", "Mỗi câu là một dòng phụ đề.",
                 "Theo dõi kênh để xem thêm nhé!"]
        step = dur / len(lines)
        cues = [{"start": round(i * step, 2), "end": round((i + 1) * step - 0.2, 2), "text": t} for i, t in enumerate(lines)]
        kinds = ["idea", "check", "chart", "heart"]
        scenes = [{"start": c["start"], "end": c["end"] + 0.2, "visual_type": kinds[i % 4], "visual_title": f"Cảnh {i + 1}",
                   "visual_body": c["text"]} for i, c in enumerate(cues)]
        return json.dumps({"title": f"{topic} (video mẫu)", "description": f"Video mẫu của {brand} về {topic}.",
                           "hashtags": ["#mau", "#video"], "script": " ".join(lines), "scenes": scenes, "cues": cues,
                           "pronunciation_notes": [], "content_notes": "Dữ liệu giả lập."}, ensure_ascii=False)
    if '"variants"' in prompt:
        return json.dumps({"variants": {
            "facebook": {"caption": f"[Facebook] {topic} — bài mẫu của {brand}.\n\nBạn nghĩ sao?", "hashtags": ["#mau"]},
            "youtube": {"title": f"{topic} | {brand}", "description": f"Mô tả mẫu cho YouTube về {topic}.",
                        "hashtags": ["#mau", "#shorts"]},
            "tiktok": {"caption": f"{topic} 🔥 theo dõi {brand} nhé!", "hashtags": ["#mau", "#fyp"]},
        }}, ensure_ascii=False)
    return json.dumps({"title": f"{topic} (bài mẫu)", "message": (
        f"✨ {topic}\n\nĐây là bài viết giả lập của {brand} để chạy thử quy trình.\n\n"
        "• Khi chọn AI thật (Claude, Claude Code, Antigravity…), nội dung sẽ theo đúng hồ sơ thương hiệu.\n"
        "• Bạn có thể sửa bài trước khi duyệt đăng.\n\n"
        "Bạn muốn đọc thêm về chủ đề nào?"), "hashtags": ["#mau", "#omnicast"]}, ensure_ascii=False)
