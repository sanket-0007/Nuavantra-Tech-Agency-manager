"""Auth endpoints (brief §8)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request

from app.core.deps import (
    RequestContext,
    get_auth_service,
    get_mfa_service,
    get_request_context,
    get_user_repository,
    get_verified_user_sensitive,
)
from app.core.rate_limit import auth_rate_limit, rate_limit
from app.models.agency import AgencySummary
from app.models.auth import (
    AcceptInvitePayload,
    AcceptInviteResponse,
    LogoutEventRequest,
    MeResponse,
    MfaChallengeResponse,
    MfaCodeRequest,
    MfaSetupResponse,
    MfaVerifyResponse,
    NotificationPrefs,
    OkResponse,
    RegisterAgencyRequest,
    RegisterAgencyResponse,
    SessionInfo,
)
from app.models.user import EmployeeSummary

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post(
    "/register-agency",
    response_model=RegisterAgencyResponse,
    status_code=201,
    dependencies=[Depends(rate_limit(auth_rate_limit()))],
)
def register_agency(
    payload: RegisterAgencyRequest,
    request: Request,
    verified=Depends(get_verified_user_sensitive),
    service=Depends(get_auth_service),
):
    """Create the agency + owner profile after Firebase signup + email verification."""
    return _wrap(service.register_agency(verified, payload), RegisterAgencyResponse)


@router.post(
    "/accept-invite",
    response_model=AcceptInviteResponse,
    dependencies=[Depends(rate_limit(auth_rate_limit()))],
)
def accept_invite(
    payload: AcceptInvitePayload,
    request: Request,
    verified=Depends(get_verified_user_sensitive),
    service=Depends(get_auth_service),
):
    return _wrap(service.accept_invite(verified, payload), AcceptInviteResponse)


@router.get("/me", response_model=MeResponse)
def me(ctx: RequestContext = Depends(get_request_context), service=Depends(get_auth_service)):
    return service.me(
        uid=ctx.uid,
        role=ctx.role,
        agency_id=ctx.agency_id,
        user_doc=ctx.user,
        agency_doc=ctx.agency,
    )


@router.get("/session", response_model=SessionInfo)
def session_info(
    ctx: RequestContext = Depends(get_request_context),
    service=Depends(get_auth_service),
):
    """Signed-in session facts for the settings → Security section (§17.4)."""
    me = service.me(
        uid=ctx.uid,
        role=ctx.role,
        agency_id=ctx.agency_id,
        user_doc=ctx.user,
        agency_doc=ctx.agency,
    )
    user_doc = ctx.user or {}
    return SessionInfo(
        uid=ctx.uid,
        email=ctx.verified.email,
        role=ctx.role,
        agencyId=ctx.agency_id,
        permissions=me.permissions,
        mfaEnabled=me.mfaEnabled,
        accountCreatedAt=user_doc.get("createdAt"),
        lastLogoutAt=user_doc.get("lastLogoutAt"),
    )


@router.get("/notification-prefs", response_model=NotificationPrefs)
def get_notification_prefs(ctx: RequestContext = Depends(get_request_context)):
    raw = (ctx.user or {}).get("notificationPrefs") or {}
    defaults = NotificationPrefs().model_dump()
    return NotificationPrefs(**{k: bool(raw.get(k, v)) for k, v in defaults.items()})


@router.put("/notification-prefs", response_model=NotificationPrefs)
def put_notification_prefs(
    payload: NotificationPrefs,
    ctx: RequestContext = Depends(get_request_context),
    users=Depends(get_user_repository),
):
    """Each user manages their own switches — no agency-scope needed."""
    users.set_notification_prefs(ctx.uid, payload.model_dump())
    return payload


@router.post("/logout-event", response_model=OkResponse)
def logout_event(
    payload: LogoutEventRequest | None = None,
    ctx: RequestContext = Depends(get_request_context),
    service=Depends(get_auth_service),
):
    service.logout_event(uid=ctx.uid, role=ctx.role, agency_id=ctx.agency_id)
    return OkResponse()


@router.post(
    "/mfa/setup",
    response_model=MfaSetupResponse,
    dependencies=[Depends(rate_limit(auth_rate_limit()))],
)
def mfa_setup(
    request: Request,
    ctx: RequestContext = Depends(get_request_context),
    service=Depends(get_mfa_service),
):
    return service.setup(uid=ctx.uid, role=ctx.role, agency_id=ctx.agency_id)


@router.post(
    "/mfa/verify",
    response_model=MfaVerifyResponse,
    dependencies=[Depends(rate_limit(auth_rate_limit()))],
)
def mfa_verify(
    payload: MfaCodeRequest,
    request: Request,
    ctx: RequestContext = Depends(get_request_context),
    service=Depends(get_mfa_service),
):
    return service.verify(uid=ctx.uid, role=ctx.role, agency_id=ctx.agency_id, code=payload.code)


@router.post(
    "/mfa/challenge",
    response_model=MfaChallengeResponse,
    dependencies=[Depends(rate_limit(auth_rate_limit()))],
)
def mfa_challenge(
    payload: MfaCodeRequest,
    request: Request,
    ctx: RequestContext = Depends(get_request_context),
    service=Depends(get_mfa_service),
):
    return service.challenge(uid=ctx.uid, role=ctx.role, agency_id=ctx.agency_id, code=payload.code)


def _wrap(result: dict, model):
    agency_doc = result.get("agency") or {}
    user_doc = result.get("user") or {}
    return model(
        agency=AgencySummary.from_record(agency_doc),
        user=EmployeeSummary.from_record(user_doc),
    )
