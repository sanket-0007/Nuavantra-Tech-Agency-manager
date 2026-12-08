"""TOTP two-factor auth (pyotp). Secrets encrypted at rest (Fernet), recovery
codes stored hashed. superAdmin: TOTP required. agencyAdmin: optional."""

from __future__ import annotations

import hashlib
import secrets
from datetime import UTC, datetime, timedelta

import pyotp
from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.logging import get_logger, log_event
from app.models.auth import MfaChallengeResponse, MfaSetupResponse, MfaVerifyResponse
from app.repositories.audit import AuditRepository
from app.repositories.users import UserRepository

logger = get_logger("nuavantra.mfa")

MFA_WINDOW_MINUTES = 10
RECOVERY_CODE_COUNT = 10
ISSUER = "Nuavantra Tech"


def _fernet() -> Fernet:
    key = get_settings().mfa_encryption_key
    if not key:
        raise AppError("MFA_NOT_CONFIGURED", "MFA is not configured on this server.", 503)
    try:
        return Fernet(key.encode("utf-8"))
    except Exception as exc:
        raise AppError("MFA_NOT_CONFIGURED", "MFA is not configured on this server.", 503) from exc


def _hash_recovery(code: str) -> str:
    return hashlib.sha256(code.strip().upper().encode("utf-8")).hexdigest()


class MfaService:
    def __init__(self, users: UserRepository, audit: AuditRepository) -> None:
        self.users = users
        self.audit = audit

    def setup(self, *, uid: str, role: str, agency_id: str | None) -> MfaSetupResponse:
        if role not in ("superAdmin", "agencyAdmin"):
            raise AppError("FORBIDDEN", "You do not have access to this resource.", 403)
        secret = pyotp.random_base32()
        encrypted = _fernet().encrypt(secret.encode("utf-8")).decode("utf-8")
        self.users.update(uid, {"mfaSecretEncrypted": encrypted, "mfaEnabled": False})
        totp = pyotp.TOTP(secret, issuer=ISSUER, name=uid)
        return MfaSetupResponse(
            secret=secret,
            otpauthUrl=totp.provisioning_uri(name=uid, issuer_name=ISSUER),
            issuer=ISSUER,
        )

    def verify(self, *, uid: str, role: str, agency_id: str | None, code: str) -> MfaVerifyResponse:
        user = self.users.get_by_uid(uid)
        if user is None or not user.get("mfaSecretEncrypted"):
            raise AppError("MFA_NOT_SET_UP", "Start two-factor setup first.", 409)
        secret = self._decrypt(user["mfaSecretEncrypted"])
        if not pyotp.TOTP(secret).verify(code.strip(), valid_window=1):
            raise AppError("MFA_INVALID_CODE", "That code is not correct. Try again.", 401)

        recovery_codes = [self._new_recovery_code() for _ in range(RECOVERY_CODE_COUNT)]
        self.users.update(
            uid,
            {
                "mfaEnabled": True,
                "mfaVerifiedAt": datetime.now(UTC),
                "mfaRecoveryHashes": [_hash_recovery(c) for c in recovery_codes],
            },
        )
        self._audit(uid, role, agency_id, "mfa.enabled")
        log_event(logger, 20, "mfa_enabled", uid=uid, role=role)
        return MfaVerifyResponse(enabled=True, recoveryCodes=recovery_codes)

    def challenge(self, *, uid: str, role: str, agency_id: str | None, code: str) -> MfaChallengeResponse:
        """Prove TOTP (or a recovery code) at login to open the 10-minute window."""
        user = self.users.get_by_uid(uid)
        if user is None or not user.get("mfaEnabled"):
            raise AppError("MFA_NOT_ENABLED", "Two-factor authentication is not enabled.", 409)
        now = datetime.now(UTC)
        code = code.strip()

        valid_totp = False
        if user.get("mfaSecretEncrypted"):
            try:
                secret = self._decrypt(user["mfaSecretEncrypted"])
                valid_totp = bool(pyotp.TOTP(secret).verify(code, valid_window=1))
            except AppError:
                valid_totp = False

        used_recovery = False
        if not valid_totp and "-" in code.upper():
            hashed = _hash_recovery(code)
            hashes = user.get("mfaRecoveryHashes") or []
            if hashed in hashes:
                hashes.remove(hashed)
                self.users.update(uid, {"mfaRecoveryHashes": hashes})
                used_recovery = True
                valid_totp = True

        if not valid_totp:
            raise AppError("MFA_INVALID_CODE", "That code is not correct. Try again.", 401)

        valid_until = now + timedelta(minutes=MFA_WINDOW_MINUTES)
        self.users.update(uid, {"mfaVerifiedAt": now})
        self._audit(uid, role, agency_id, "mfa.challenge_passed", {"recoveryUsed": used_recovery})
        return MfaChallengeResponse(verified=True, validUntil=valid_until)

    def assert_fresh(self, user_doc: dict | None) -> None:
        """Gate for sensitive routes: MFA must have passed within the window."""
        if not user_doc or not user_doc.get("mfaEnabled"):
            raise AppError("MFA_REQUIRED", "Two-factor authentication must be completed first.", 403)
        verified_at = user_doc.get("mfaVerifiedAt")
        if not isinstance(verified_at, datetime):
            raise AppError("MFA_REQUIRED", "Two-factor authentication must be completed first.", 403)
        if datetime.now(UTC) - verified_at > timedelta(minutes=MFA_WINDOW_MINUTES):
            raise AppError("MFA_REQUIRED", "Two-factor authentication must be completed first.", 403)

    @staticmethod
    def _decrypt(encrypted: str) -> str:
        try:
            return _fernet().decrypt(encrypted.encode("utf-8")).decode("utf-8")
        except (InvalidToken, ValueError) as exc:
            raise AppError("MFA_NOT_CONFIGURED", "MFA is not configured on this server.", 503) from exc

    @staticmethod
    def _new_recovery_code() -> str:
        raw = secrets.token_hex(4).upper()  # e.g. 3F9A2C71
        return f"{raw[:4]}-{raw[4:]}"

    def _audit(self, uid: str, role: str, agency_id: str | None, action: str, metadata: dict | None = None) -> None:
        if agency_id:
            self.audit.append_activity(
                agency_id,
                {
                    "actorUid": uid,
                    "actorRole": role,
                    "action": action,
                    "targetType": "user",
                    "targetId": uid,
                    "metadata": metadata or {},
                },
            )
        else:
            self.audit.append_platform(
                {
                    "actorUid": uid,
                    "actorRole": role,
                    "action": action,
                    "targetType": "user",
                    "targetId": uid,
                    "agencyId": None,
                    "metadata": metadata or {},
                    "requestId": None,
                }
            )
