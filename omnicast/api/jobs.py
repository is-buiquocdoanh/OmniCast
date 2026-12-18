"""API việc nền: /api/jobs"""
from __future__ import annotations

from fastapi import APIRouter

from omnicast import jobs

router = APIRouter(prefix="/api/jobs", tags=["Việc nền"])


@router.get("")
def list_jobs(brand_id: int | None = None) -> dict:
    return {"items": jobs.list_jobs(brand_id)}


@router.get("/{job_id}")
def get_job(job_id: int) -> dict:
    return jobs.get(job_id)
