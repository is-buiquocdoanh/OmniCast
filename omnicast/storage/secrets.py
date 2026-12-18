"""Bí mật cục bộ (API key, token OAuth) trong ``.local_private/secrets.json`` — ngoài thư mục web, không commit.

Khoá gợi ý: ``ai`` (cấu hình nhà cung cấp AI), ``connection:<id>`` (token OAuth của một kết nối, Giai đoạn 2).
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from omnicast import config


def store() -> Path:
    return config.PRIVATE_DIR / "secrets.json"


def read() -> dict[str, Any]:
    try:
        value = json.loads(store().read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def write(value: dict[str, Any]) -> None:
    """Ghi nguyên tử (file tạm → đổi tên); Linux: thư mục 700, file 600."""
    path = store()
    path.parent.mkdir(parents=True, exist_ok=True)
    if os.name != "nt":
        path.parent.chmod(0o700)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    if os.name != "nt":
        tmp.chmod(0o600)
    tmp.replace(path)


def get(key: str, default: Any = None) -> Any:
    return read().get(key, default)


def put(key: str, value: Any) -> None:
    data = read()
    data[key] = value
    write(data)
