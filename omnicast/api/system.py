"""API hệ thống: tình trạng server, danh sách nền tảng, số liệu tổng quan."""
from __future__ import annotations

from fastapi import APIRouter

from omnicast import __version__
from omnicast.ai import providers
from omnicast.automation import scheduler
from omnicast.platforms import base
from omnicast.publishing import service as publishing
from omnicast.storage import db

router = APIRouter(prefix="/api", tags=["Hệ thống"])


@router.get("/health")
def health() -> dict:
    with db.connect() as conn:
        version = conn.execute("PRAGMA user_version").fetchone()[0]
    return {"ok": True, "version": __version__, "db_version": version}


@router.get("/platforms")
def platforms() -> dict:
    return {"items": [{"id": p, "label": base.PLATFORM_LABELS[p], "ready": p in base.REGISTRY}
                      for p in base.CHANNEL_PLATFORMS]}


@router.get("/dashboard")
def dashboard() -> dict:
    with db.connect() as conn:
        count = lambda sql: conn.execute(sql).fetchone()[0]
        return {
            "brands": count("SELECT COUNT(*) FROM brands WHERE active = 1"),
            "channels": count("SELECT COUNT(*) FROM channels"),
            "unassigned_channels": count("SELECT COUNT(*) FROM channels WHERE brand_id IS NULL"),
            "jobs_running": count("SELECT COUNT(*) FROM jobs WHERE status IN ('queued', 'running')"),
            "ideas_new": count("SELECT COUNT(*) FROM ideas WHERE status = 'new'"),
            "contents": count("SELECT COUNT(*) FROM contents"),
            "recent_failed_jobs": [dict(r) for r in conn.execute(
                "SELECT id, kind, error, finished_at FROM jobs WHERE status = 'failed' ORDER BY id DESC LIMIT 5")],
            "ai": _ai_summary(),
            "posts": publishing.stats(),
            "connections_error": [dict(r) for r in conn.execute(
                "SELECT id, platform, account_name, note FROM connections WHERE status != 'ok'")],
            "scheduler": {k: scheduler.state[k] for k in ("active", "blocked", "last_tick", "last_error", "published")},
        }


def _ai_summary() -> dict:
    """AI mặc định có sẵn sàng không (không gọi ``public_status`` vì nó chạy ``agy models`` — chậm)."""
    cfg = providers.load_config()
    name = cfg.get("default") or "claude"
    sub = cfg.get(name) or {}
    ready = {"claude": bool(sub.get("api_key")), "openai": bool(sub.get("api_key")),
             "claude_code": bool(providers.find_claude_cli(sub.get("path"))),
             "antigravity": bool(providers.find_agy_cli(sub.get("path")))}.get(name, True)
    return {"default": name, "name": providers.PROVIDERS.get(name, {}).get("name", name), "ready": ready}
