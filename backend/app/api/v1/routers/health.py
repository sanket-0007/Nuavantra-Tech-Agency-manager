"""Health endpoint (no auth, no Firestore reads — cheap for uptime checks)."""

from __future__ import annotations

from fastapi import APIRouter

from app.core.config import get_settings

router = APIRouter(tags=["health"])


@router.get("/health")
def health() -> dict:
    settings = get_settings()
    return {
        "status": "ok",
        "service": "nuavantra-tech-api",
        "version": settings.app_version,
        "env": settings.app_env,
        "project": settings.firebase_project_id,
    }
