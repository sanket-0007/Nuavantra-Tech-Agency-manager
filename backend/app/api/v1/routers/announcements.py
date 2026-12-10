"""Platform announcements readable inside every agency dashboard (§17.5).

Privacy rule: announcements are platform-wide public messages — no agency
data flows the other way. Reads only; writes live under /platform.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from app.core.deps import RequestContext, get_platform_repository, get_request_context
from app.repositories.platform import PlatformRepository

router = APIRouter(tags=["announcements"])


@router.get("/announcements")
def list_announcements(
    ctx: RequestContext = Depends(get_request_context),
    platform: PlatformRepository = Depends(get_platform_repository),
    limit: int = Query(default=20, ge=1, le=50),
):
    """Enabled announcements + maintenance notice, newest first (metadata only)."""
    items, _next = platform.list_announcements(limit=limit, enabled_only=True)
    settings = platform.get_settings()
    return {
        "items": [
            {
                "id": item.get("id", ""),
                "title": item.get("title", ""),
                "body": item.get("body", ""),
                "createdAt": item.get("createdAt"),
            }
            for item in items
        ],
        "maintenance": {
            "enabled": bool(settings.get("maintenanceBannerEnabled", False)),
            "message": str(settings.get("maintenanceBannerMessage") or ""),
        },
    }


__all__ = ["router"]
