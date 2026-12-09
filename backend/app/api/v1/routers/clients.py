"""Client & Service CRUD — agencyAdmin manages, members read.

All handlers resolve the agency from the verified ID token via RequestContext
(never from the request body), pass it explicitly to repositories, and audit
every mutation.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status

from app.core.deps import (
    RequestContext,
    agency_scope,
    get_audit_repository,
    get_stats_repository,
    require_permission,
)
from app.core.errors import AppError
from app.core.ids import new_doc_id, validate_doc_id
from app.core.permissions import Permission
from app.core.rate_limit import rate_limit
from app.core.urls import validate_safe_url
from app.repositories.base import server_now
from app.repositories.clients import ClientRepository
from app.repositories.services import ServiceRepository
from app.schemas.client import (
    ClientCreate,
    ClientOut,
    ClientUpdate,
    LiveLinkIn,
    ServiceCreate,
    ServiceOut,
    ServiceUpdate,
)

router = APIRouter(tags=["clients"])

# Mutations are rate-limited harder than reads (writes are the abuse surface).
WRITE_LIMIT = "30/minute"


def get_client_repository() -> ClientRepository:
    return ClientRepository()


def get_service_repository() -> ServiceRepository:
    return ServiceRepository()


def _audit(audit_repo, ctx: RequestContext, *, action: str, target_type: str,
           target_id: str, changes: dict[str, tuple[object, object]]) -> None:
    audit_repo.append_activity(
        agency_scope(ctx),
        {
            "actorUid": ctx.verified.uid,
            "actorRole": ctx.verified.role,
            "action": action,
            "targetType": target_type,
            "targetId": target_id,
            "agencyId": agency_scope(ctx),
            "metadata": {"changes": {k: str(v) for k, v in list(changes.items())[:10]}},
        },
    )


def _client_out(c) -> ClientOut:
    return ClientOut(
        id=c.id, name=c.name, status=c.status, ownerId=c.owner_id,
        brandKit=c.brand_kit, notes=c.notes, liveLinks=c.live_links,
        createdAt=c.created_at,
        updatedAt=c.updated_at, isDeleted=c.is_deleted,
    )


def _service_out(s) -> ServiceOut:
    return ServiceOut(
        id=s.id, name=s.name, description=s.description,
        defaultRatePerHour=s.default_rate_per_hour, status=s.status,
        createdAt=s.created_at, updatedAt=s.updated_at,
    )


# ------------------------------------------------------------------- clients


@router.get("/clients")
def list_clients(
    response: Response,
    ctx: RequestContext = Depends(require_permission(Permission.CLIENTS_READ)),
    repo: ClientRepository = Depends(get_client_repository),
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    q: Annotated[str | None, Query(max_length=80)] = None,
    cursor: Annotated[str | None, Query(max_length=512)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 25,
) -> dict:
    items, next_cursor = repo.list(
        agency_scope(ctx), status=status_filter, q=q, cursor=cursor, limit=limit
    )
    if next_cursor:
        response.headers["X-Next-Cursor"] = next_cursor
    return {
        "items": [_client_out(c).model_dump(mode="json") for c in items],
        "nextCursor": next_cursor,
    }


@router.post(
    "/clients",
    response_model=ClientOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit(WRITE_LIMIT))],
)
def create_client(
    payload: ClientCreate,
    ctx: RequestContext = Depends(require_permission(Permission.CLIENTS_WRITE)),
    repo: ClientRepository = Depends(get_client_repository),
    audit=Depends(get_audit_repository),
    stats_repo=Depends(get_stats_repository),
) -> ClientOut:
    client_id = new_doc_id()
    data = payload.model_dump()
    brand = data.pop("brandKit", None)
    data["brandKit"] = brand or {}
    data["nameLower"] = data["name"].lower()
    created = repo.create(agency_scope(ctx), data, client_id=client_id)
    stats_repo.apply_client_change(agency_scope(ctx),
                                               before=None, after=created)
    _audit(audit, ctx, action="client.created", target_type="client",
           target_id=client_id, changes={"name": ("", created.name)})
    return _client_out(created)


@router.get(
    "/clients/{client_id}",
    response_model=ClientOut,
)
def get_client(
    client_id: str,
    ctx: RequestContext = Depends(require_permission(Permission.CLIENTS_READ)),
    repo: ClientRepository = Depends(get_client_repository),
) -> ClientOut:
    return _client_out(repo.require(agency_scope(ctx), client_id))


@router.patch(
    "/clients/{client_id}",
    response_model=ClientOut,
    dependencies=[Depends(rate_limit(WRITE_LIMIT))],
)
def update_client(
    client_id: str,
    payload: ClientUpdate,
    ctx: RequestContext = Depends(require_permission(Permission.CLIENTS_WRITE)),
    repo: ClientRepository = Depends(get_client_repository),
    audit=Depends(get_audit_repository),
    stats_repo=Depends(get_stats_repository),
) -> ClientOut:
    scope = agency_scope(ctx)
    existing = repo.require(scope, client_id)
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise AppError("NO_CHANGES", "No changes supplied.", 422)
    if "brandKit" in changes:
        changes["brandKit"] = changes["brandKit"] or {}
    if "name" in changes:
        changes["nameLower"] = changes["name"].lower()
    updated = repo.update(scope, client_id, changes)
    stats_repo.apply_client_change(scope,
                                               before=existing, after=updated)
    _audit(audit, ctx, action="client.updated", target_type="client",
           target_id=client_id,
           changes={k: (str(existing.name) if k == "name" else "-", str(v))
                    for k, v in changes.items()})
    return _client_out(updated)


MAX_LIVE_LINKS = 20  # brief §17.3: bounded per client


@router.post(
    "/clients/{client_id}/links",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit(WRITE_LIMIT))],
)
def add_live_link(
    client_id: str,
    payload: LiveLinkIn,
    ctx: RequestContext = Depends(require_permission(Permission.CLIENTS_WRITE)),
    repo: ClientRepository = Depends(get_client_repository),
    audit=Depends(get_audit_repository),
) -> dict:
    """Attach a Live Link (Meta Ads, GA4, PageSpeed, Drive, …) to a client.

    URL hygiene is enforced server-side: https-only, no credentials, bounded
    length — javascript:/data:/http: are rejected with 422.
    """
    scope = agency_scope(ctx)
    validate_doc_id(client_id, field="clientId")
    existing = repo.require(scope, client_id)
    if len(existing.live_links) >= MAX_LIVE_LINKS:
        raise AppError(
            "LINK_LIMIT",
            f"A client can have at most {MAX_LIVE_LINKS} live links.",
            422,
        )
    url = validate_safe_url(payload.url, field="url")
    link = {
        "id": new_doc_id(),
        "label": payload.label.strip(),
        "url": url,
        "kind": payload.kind,
        "addedBy": ctx.uid,
        "addedAt": server_now(),
    }
    updated = repo.update(
        scope, client_id, {"liveLinks": [*existing.live_links, link]}
    )
    _audit(audit, ctx, action="client.link_added", target_type="client",
           target_id=client_id, changes={"link": ("", payload.label.strip())})
    return _client_out(updated).liveLinks[-1]


@router.delete(
    "/clients/{client_id}/links/{link_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(rate_limit(WRITE_LIMIT))],
)
def remove_live_link(
    client_id: str,
    link_id: str,
    ctx: RequestContext = Depends(require_permission(Permission.CLIENTS_WRITE)),
    repo: ClientRepository = Depends(get_client_repository),
    audit=Depends(get_audit_repository),
) -> Response:
    scope = agency_scope(ctx)
    validate_doc_id(client_id, field="clientId")
    validate_doc_id(link_id, field="linkId")
    existing = repo.require(scope, client_id)
    remaining = [lnk for lnk in existing.live_links if lnk.get("id") != link_id]
    if len(remaining) == len(existing.live_links):
        raise AppError("LINK_NOT_FOUND", "Live link not found.", 404)
    repo.update(scope, client_id, {"liveLinks": remaining})
    _audit(audit, ctx, action="client.link_removed", target_type="client",
           target_id=client_id, changes={"link": (link_id, "")})
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete(
    "/clients/{client_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(rate_limit(WRITE_LIMIT))],
)
def delete_client(
    client_id: str,
    ctx: RequestContext = Depends(require_permission(Permission.CLIENTS_WRITE)),
    repo: ClientRepository = Depends(get_client_repository),
    audit=Depends(get_audit_repository),
    stats_repo=Depends(get_stats_repository),
) -> Response:
    scope = agency_scope(ctx)
    snapshot = repo.require(scope, client_id)
    repo.soft_delete(scope, client_id, actor_uid=ctx.verified.uid)
    stats_repo.apply_client_change(scope,
                                               before=snapshot, after=None)
    _audit(audit, ctx, action="client.deleted", target_type="client",
           target_id=client_id, changes={"isDeleted": (False, True)})
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/clients/{client_id}/restore",
    response_model=ClientOut,
)
def restore_client(
    client_id: str,
    ctx: RequestContext = Depends(require_permission(Permission.CLIENTS_WRITE)),
    repo: ClientRepository = Depends(get_client_repository),
    audit=Depends(get_audit_repository),
    stats_repo=Depends(get_stats_repository),
) -> ClientOut:
    scope = agency_scope(ctx)
    existing = repo.require(scope, client_id)
    if not existing.is_deleted:
        raise AppError("CLIENT_NOT_DELETED", "Client is not deleted.", 409)
    repo.restore(scope, client_id)
    restored = repo.require(scope, client_id)
    stats_repo.apply_client_change(scope,
                                               before=existing, after=restored)
    _audit(audit, ctx, action="client.restored", target_type="client",
           target_id=client_id, changes={"isDeleted": (True, False)})
    return _client_out(repo.require(scope, client_id))


# ------------------------------------------------------------------ services


@router.get("/services")
def list_services(
    response: Response,
    ctx: RequestContext = Depends(require_permission(Permission.SERVICES_READ)),
    repo: ServiceRepository = Depends(get_service_repository),
    status_filter: Annotated[str | None, Query(alias="status")] = None,
    cursor: Annotated[str | None, Query(max_length=512)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> dict:
    items, next_cursor = repo.list(
        agency_scope(ctx), status=status_filter, cursor=cursor, limit=limit
    )
    if next_cursor:
        response.headers["X-Next-Cursor"] = next_cursor
    return {
        "items": [_service_out(s).model_dump(mode="json") for s in items],
        "nextCursor": next_cursor,
    }


@router.post(
    "/services",
    response_model=ServiceOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(rate_limit(WRITE_LIMIT))],
)
def create_service(
    payload: ServiceCreate,
    ctx: RequestContext = Depends(require_permission(Permission.SERVICES_WRITE)),
    repo: ServiceRepository = Depends(get_service_repository),
    audit=Depends(get_audit_repository),
) -> ServiceOut:
    service_id = new_doc_id()
    created = repo.create(agency_scope(ctx), payload.model_dump(), service_id=service_id)
    _audit(audit, ctx, action="service.created", target_type="service",
           target_id=service_id, changes={"name": ("", created.name)})
    return _service_out(created)


@router.patch(
    "/services/{service_id}",
    response_model=ServiceOut,
)
def update_service(
    service_id: str,
    payload: ServiceUpdate,
    ctx: RequestContext = Depends(require_permission(Permission.SERVICES_WRITE)),
    repo: ServiceRepository = Depends(get_service_repository),
    audit=Depends(get_audit_repository),
) -> ServiceOut:
    scope = agency_scope(ctx)
    repo.require(scope, service_id)
    changes = payload.model_dump(exclude_unset=True)
    if not changes:
        raise AppError("NO_CHANGES", "No changes supplied.", 422)
    updated = repo.update(scope, service_id, changes)
    _audit(audit, ctx, action="service.updated", target_type="service",
           target_id=service_id, changes={k: ("-", str(v)) for k, v in changes.items()})
    return _service_out(updated)


@router.delete(
    "/services/{service_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_service(
    service_id: str,
    ctx: RequestContext = Depends(require_permission(Permission.SERVICES_WRITE)),
    repo: ServiceRepository = Depends(get_service_repository),
    audit=Depends(get_audit_repository),
) -> Response:
    scope = agency_scope(ctx)
    repo.require(scope, service_id)
    repo.soft_delete(scope, service_id)
    _audit(audit, ctx, action="service.deleted", target_type="service",
           target_id=service_id, changes={"isDeleted": (False, True)})
    return Response(status_code=status.HTTP_204_NO_CONTENT)


__all__ = ["router"]
