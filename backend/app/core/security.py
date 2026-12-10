"""ID-token verification and custom-claims management (Firebase-backed)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from app.core.errors import AppError

VALID_ROLES = {"superAdmin", "agencyAdmin", "employee", "client"}


@dataclass(frozen=True)
class VerifiedUser:
    """Identity extracted ONLY from a verified Firebase ID token."""

    uid: str
    email: str | None
    email_verified: bool
    role: str | None
    agency_id: str | None
    disabled: bool = False
    # Firebase `auth_time` claim: when the credential was last presented
    # (sign-in / reauthenticate). Used for re-auth-gated actions (§17.5).
    auth_time: float | None = None


class TokenVerifier(Protocol):
    def verify(self, token: str, *, check_revoked: bool = False) -> VerifiedUser: ...


class ClaimsManager(Protocol):
    def set_claims(self, uid: str, role: str, agency_id: str | None, *, disabled: bool = False) -> None: ...

    def clear_claims(self, uid: str) -> None: ...

    def revoke_sessions(self, uid: str) -> None: ...


class FirebaseAuthVerifier:
    """Verifies signature, expiry, audience (project) and revocation via Firebase Admin."""

    def verify(self, token: str, *, check_revoked: bool = False) -> VerifiedUser:
        from app.core.firebase import get_auth_admin

        try:
            claims = get_auth_admin().verify_id_token(token, check_revoked=check_revoked)
        except Exception as exc:  # firebase_admin raises various ValueError/ClientError types
            if "revoked" in str(exc).lower() or "disabled" in str(exc).lower():
                raise AppError("TOKEN_REVOKED", "Session is no longer valid. Please sign in again.", 401) from exc
            raise AppError("INVALID_TOKEN", "Authentication failed.", 401) from exc

        role = claims.get("role")
        agency_id = claims.get("agencyId")
        if role is not None and role not in VALID_ROLES:
            raise AppError("INVALID_TOKEN", "Authentication failed.", 401)
        auth_time = claims.get("auth_time")
        return VerifiedUser(
            uid=claims["uid"],
            email=claims.get("email"),
            email_verified=bool(claims.get("email_verified", False)),
            role=role,
            agency_id=agency_id,
            disabled=bool(claims.get("disabled", False)),
            auth_time=float(auth_time) if auth_time is not None else None,
        )


class FirebaseAuthClaimsManager:
    """The ONLY place custom claims are written (never from user input paths)."""

    def set_claims(self, uid: str, role: str, agency_id: str | None, *, disabled: bool = False) -> None:
        from app.core.firebase import get_auth_admin

        if role not in VALID_ROLES:
            raise AppError("INTERNAL_ERROR", "Could not complete the request.", 500)
        get_auth_admin().set_custom_user_claims(
            uid, {"role": role, "agencyId": agency_id, "disabled": disabled}
        )

    def clear_claims(self, uid: str) -> None:
        from app.core.firebase import get_auth_admin

        get_auth_admin().set_custom_user_claims(uid, {"role": None, "agencyId": None})

    def revoke_sessions(self, uid: str) -> None:
        """Force refresh-token revocation so claims re-sync on next sign-in."""
        from app.core.firebase import get_auth_admin

        get_auth_admin().revoke_refresh_tokens(uid)
