"""Request dependencies: token verification, RBAC, tenant isolation, status gates.

Authorization rules (brief §3/§5/§7):
  * ID token verified on every request (signature, expiry, audience, revocation on sensitive ops).
  * email_verified required before ANY API access.
  * role + agencyId come only from verified custom claims — never from bodies/URLs.
  * agencyId is passed explicitly to every repository call (cross-tenant impossible by construction).
  * user status (disabled) and agency status (pending/suspended) checked on every request.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

from fastapi import Depends, Request

from app.core.cache import TTLCache
from app.core.config import get_settings
from app.core.errors import AppError
from app.core.permissions import Permission, effective_permissions

if TYPE_CHECKING:
    from app.repositories.stats import StatsRepository
from app.core.security import ClaimsManager, TokenVerifier, VerifiedUser

# ---- provider singletons (overridden in tests via hooks) -----------------------

_token_verifier: TokenVerifier | None = None
_claims_manager: ClaimsManager | None = None


def get_token_verifier() -> TokenVerifier:
    global _token_verifier
    if _token_verifier is None:
        from app.core.security import FirebaseAuthVerifier

        _token_verifier = FirebaseAuthVerifier()
    return _token_verifier


def get_claims_manager() -> ClaimsManager:
    global _claims_manager
    if _claims_manager is None:
        from app.core.security import FirebaseAuthClaimsManager

        _claims_manager = FirebaseAuthClaimsManager()
    return _claims_manager


def set_token_verifier(verifier: TokenVerifier | None) -> None:
    """Test hook: swap ID-token verification."""
    global _token_verifier
    _token_verifier = verifier


def set_claims_manager(manager: ClaimsManager | None) -> None:
    """Test hook: swap custom-claims writes."""
    global _claims_manager
    _claims_manager = manager


# ---- repository providers (Firestore-backed; overridden in tests) ---------------


def get_default_service_repository():
    from app.api.v1.routers.clients import get_service_repository

    return get_service_repository()


def get_default_template_repository():
    from app.api.v1.routers.tasks import get_template_repository

    return get_template_repository()


def get_user_repository():
    from app.repositories.users import UserRepository

    return UserRepository()


def get_agency_repository():
    from app.repositories.agencies import AgencyRepository

    return AgencyRepository()


def get_invite_repository():
    from app.repositories.invites import InviteRepository

    return InviteRepository()


def get_audit_repository():
    from app.repositories.audit import AuditRepository

    return AuditRepository()


def get_stats_repository() -> StatsRepository:
    """Pre-aggregated dashboard stats (`agencies/{aid}/stats/current`)."""
    from app.repositories.stats import StatsRepository as _StatsRepository

    return _StatsRepository()


def get_platform_repository():
    from app.repositories.platform import PlatformRepository

    return PlatformRepository()


# ---- service providers (tests override these with services built on fakes) -----


def get_auth_service(
    users=Depends(get_user_repository),
    agencies=Depends(get_agency_repository),
    invites=Depends(get_invite_repository),
    platform=Depends(get_platform_repository),
    audit=Depends(get_audit_repository),
    services=Depends(get_default_service_repository),
    templates=Depends(get_default_template_repository),
):
    from app.services.auth_service import AuthService

    return AuthService(
        users, agencies, invites, platform, audit, get_claims_manager(),
        services=services, templates=templates,
    )


def get_invite_service(
    invites=Depends(get_invite_repository),
    users=Depends(get_user_repository),
    agencies=Depends(get_agency_repository),
    audit=Depends(get_audit_repository),
):
    from app.services.invite_service import InviteService

    return InviteService(invites, users, agencies, audit)


def get_mfa_service(
    users=Depends(get_user_repository),
    audit=Depends(get_audit_repository),
):
    from app.services.mfa_service import MfaService

    return MfaService(users, audit)


def get_platform_service(
    agencies=Depends(get_agency_repository),
    users=Depends(get_user_repository),
    platform=Depends(get_platform_repository),
    audit=Depends(get_audit_repository),
):
    from app.services.platform_service import PlatformService

    return PlatformService(agencies, users, platform, audit)


# ---- request context ------------------------------------------------------------


@dataclass
class RequestContext:
    verified: VerifiedUser
    user: dict | None
    agency: dict | None

    @property
    def uid(self) -> str:
        return self.verified.uid

    @property
    def role(self) -> str:
        return self.verified.role or ""

    @property
    def agency_id(self) -> str | None:
        return self.verified.agency_id

    @property
    def permissions(self) -> frozenset[Permission]:
        overrides = (self.user or {}).get("permissions") or {}
        return effective_permissions(self.role, overrides)


_status_cache: TTLCache[tuple] = TTLCache(ttl_seconds=30.0)


def clear_context_cache() -> None:
    _status_cache.clear()


def _bearer_token(request: Request) -> str:
    header = request.headers.get("authorization", "")
    if not header:
        raise AppError("MISSING_TOKEN", "Authentication required.", 401)
    parts = header.split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
        raise AppError("MISSING_TOKEN", "Authentication required.", 401)
    return parts[1].strip()


async def _verify_request(
    request: Request, verifier: TokenVerifier, *, check_revoked: bool
) -> VerifiedUser:
    token = _bearer_token(request)
    user = verifier.verify(token, check_revoked=check_revoked)
    if user.disabled:
        raise AppError("ACCOUNT_DISABLED", "This account has been disabled.", 403)
    if not user.email_verified:
        raise AppError(
            "EMAIL_NOT_VERIFIED",
            "Please verify your email address before continuing.",
            403,
        )
    # Note: roleless tokens are allowed here — register-agency / accept-invite are
    # called BEFORE the first role claims exist. Everything else uses
    # get_request_context, which requires a provisioned profile + matching claims.
    return user


async def get_verified_user(
    request: Request,
    verifier: TokenVerifier = Depends(get_token_verifier),
) -> VerifiedUser:
    """Verify the ID token. Every route builds on this."""
    return await _verify_request(request, verifier, check_revoked=False)


async def get_verified_user_sensitive(
    request: Request,
    verifier: TokenVerifier = Depends(get_token_verifier),
) -> VerifiedUser:
    """Revocation-checked verification for sensitive actions (registration, invite
    acceptance, employee role/status changes)."""
    return await _verify_request(request, verifier, check_revoked=True)


async def get_request_context(
    request: Request,
    verified: VerifiedUser = Depends(get_verified_user),
    user_repo=Depends(get_user_repository),
    agency_repo=Depends(get_agency_repository),
) -> RequestContext:
    """Token + profile + status gates (user disabled / agency pending|suspended)."""
    settings = get_settings()
    use_cache = not settings.is_production and settings.app_env != "test"

    cache_key = f"{verified.uid}:{verified.role}:{verified.agency_id}"
    cached = _status_cache.get(cache_key) if use_cache else None
    if cached is not None:
        user_doc, agency_doc = cached
        return RequestContext(verified=verified, user=user_doc, agency=agency_doc)

    user_doc = user_repo.get_by_uid(verified.uid)
    if user_doc is None:
        if not verified.role:
            raise AppError(
                "NOT_REGISTERED",
                "Complete your account setup to continue.",
                403,
            )
        raise AppError("ACCOUNT_NOT_FOUND", "Your account is not available.", 403)
    if not verified.role:
        raise AppError("NOT_REGISTERED", "Complete your account setup to continue.", 403)
    if user_doc.get("status") == "disabled":
        raise AppError("ACCOUNT_DISABLED", "This account has been disabled.", 403)
    # Claims <-> profile consistency: a role/agency change on the server wins
    # immediately; stale tokens are rejected until the client re-authenticates.
    if user_doc.get("role") != verified.role or user_doc.get("agencyId") != verified.agency_id:
        raise AppError(
            "INVALID_CLAIMS",
            "Your access level has changed. Please sign in again.",
            403,
        )

    agency_doc = None
    if verified.role in ("agencyAdmin", "employee", "client"):
        if not verified.agency_id:
            raise AppError("INVALID_CLAIMS", "Your account is not fully set up yet.", 403)
        # Tenant isolation: agency comes from the verified token only.
        agency_doc = agency_repo.get_by_id(verified.agency_id)
        if agency_doc is None:
            raise AppError("AGENCY_NOT_FOUND", "Your workspace is not available.", 403)
        status = agency_doc.get("status")
        if status == "suspended":
            raise AppError("AGENCY_SUSPENDED", "This workspace has been suspended.", 403)
        if status == "pending":
            raise AppError(
                "AGENCY_PENDING",
                "Your agency is awaiting platform approval. You will receive access once approved.",
                403,
            )
        if status == "deleted":
            raise AppError("AGENCY_NOT_FOUND", "Your workspace is not available.", 403)

    if use_cache:
        _status_cache.set(cache_key, (user_doc, agency_doc))
    return RequestContext(verified=verified, user=user_doc, agency=agency_doc)


def require_role(*roles: str) -> Callable[..., RequestContext]:
    """Deny-by-default role gate, e.g. require_role('agencyAdmin')."""

    def dependency(ctx: RequestContext = Depends(get_request_context)) -> RequestContext:
        if ctx.role not in roles:
            raise AppError("FORBIDDEN", "You do not have access to this resource.", 403)
        return ctx

    return dependency


def require_permission(permission: Permission) -> Callable[..., RequestContext]:
    """Deny-by-default permission gate using the central matrix + employee toggles."""

    def dependency(ctx: RequestContext = Depends(get_request_context)) -> RequestContext:
        if permission not in ctx.permissions:
            raise AppError("FORBIDDEN", "You do not have access to this resource.", 403)
        return ctx

    return dependency


def require_platform_admin(
    ctx: RequestContext = Depends(get_request_context),
) -> RequestContext:
    """superAdmin only — used by every /platform route."""
    if ctx.role != "superAdmin" or Permission.PLATFORM_MANAGE not in ctx.permissions:
        raise AppError("FORBIDDEN", "You do not have access to this resource.", 403)
    return ctx


def agency_scope(ctx: RequestContext) -> str:
    """The ONLY source of agencyId for repository calls (from verified claims)."""
    if not ctx.verified.agency_id:
        raise AppError("INVALID_CLAIMS", "Your account is not fully set up yet.", 403)
    return ctx.verified.agency_id
