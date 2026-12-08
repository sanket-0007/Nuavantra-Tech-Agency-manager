"""In-memory fakes implementing the same interfaces as the Firestore repositories
and the Firebase auth gateway. Used by the whole API test suite so tests run
without the Firestore/Auth emulators (they run in CI for rules tests)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from app.core.errors import AppError
from app.core.ids import new_doc_id
from app.core.security import VerifiedUser
from app.repositories.base import SCHEMA_VERSION, server_now


def _sorted_by_created(docs: dict[str, dict]) -> list[tuple[str, dict]]:
    return sorted(
        docs.items(),
        key=lambda kv: (kv[1].get("createdAt") or datetime.min.replace(tzinfo=UTC)),
        reverse=True,
    )


class FakeUserRepository:
    def __init__(self) -> None:
        self.store: dict[str, dict[str, Any]] = {}

    def get_by_uid(self, uid: str) -> dict[str, Any] | None:
        return self.store.get(uid)

    def create(self, uid: str, data: dict[str, Any]) -> dict[str, Any]:
        now = server_now()
        record = {
            "id": uid,
            "createdAt": now,
            "updatedAt": now,
            "schemaVersion": SCHEMA_VERSION,
            "isDeleted": False,
            **data,
        }
        self.store[uid] = record
        return record

    def update(self, uid: str, fields: dict[str, Any]) -> None:
        if uid not in self.store:
            raise KeyError(f"missing user {uid}")
        self.store[uid].update({**fields, "updatedAt": server_now()})

    def list_by_agency(
        self, agency_id: str, *, cursor: str | None = None, limit: int = 25
    ) -> tuple[list[dict[str, Any]], str | None]:
        import base64

        pairs = [(u, d) for u, d in _sorted_by_created(self.store) if d.get("agencyId") == agency_id]
        start = 0
        if cursor:
            raw = base64.urlsafe_b64decode(cursor.encode()).decode()
            for idx, (u, _) in enumerate(pairs):
                if u == raw:
                    start = idx + 1
                    break
        page = pairs[start : start + limit]
        next_cursor = (
            base64.urlsafe_b64encode(page[-1][0].encode()).decode() if len(page) == limit else None
        )
        return [d for _, d in page], next_cursor

    def count_by_agency(self, agency_id: str) -> int:
        return sum(1 for d in self.store.values() if d.get("agencyId") == agency_id)

    def touch_login(self, uid: str) -> None:
        self.update(uid, {"lastLoginAt": server_now()})

    def touch_logout(self, uid: str) -> None:
        self.update(uid, {"lastLogoutAt": server_now()})


class FakeAgencyRepository:
    def __init__(self) -> None:
        self.store: dict[str, dict[str, Any]] = {}

    def get_by_id(self, agency_id: str) -> dict[str, Any] | None:
        return self.store.get(agency_id)

    def create(self, data: dict[str, Any], *, agency_id: str | None = None) -> dict[str, Any]:
        aid = agency_id or new_doc_id()
        now = server_now()
        record = {
            "id": aid,
            "createdAt": now,
            "updatedAt": now,
            "schemaVersion": SCHEMA_VERSION,
            "isDeleted": False,
            **data,
        }
        self.store[aid] = record
        return record

    def update(self, agency_id: str, fields: dict[str, Any]) -> None:
        if agency_id not in self.store:
            raise KeyError(f"missing agency {agency_id}")
        self.store[agency_id].update({**fields, "updatedAt": server_now()})

    def list_platform(
        self, *, cursor: str | None = None, limit: int = 25, status: str | None = None
    ) -> tuple[list[dict[str, Any]], str | None]:
        import base64

        pairs = [
            (i, d)
            for i, d in _sorted_by_created(self.store)
            if status is None or d.get("status") == status
        ]
        start = 0
        if cursor:
            raw = base64.urlsafe_b64decode(cursor.encode()).decode()
            for idx, (i, _) in enumerate(pairs):
                if i == raw:
                    start = idx + 1
                    break
        page = pairs[start : start + limit]
        next_cursor = (
            base64.urlsafe_b64encode(page[-1][0].encode()).decode() if len(page) == limit else None
        )
        return [d for _, d in page], next_cursor

    def soft_delete(self, agency_id: str, *, actor_uid: str) -> None:
        self.update(
            agency_id,
            {"isDeleted": True, "status": "deleted", "deletedAt": server_now(), "deletedBy": actor_uid},
        )


class FakeInviteRepository:
    def __init__(self) -> None:
        self.store: dict[str, dict[str, Any]] = {}

    def get_by_token_hash(self, token_hash: str) -> dict[str, Any] | None:
        return self.store.get(token_hash)

    def get(self, invite_id: str, *, agency_id: str) -> dict[str, Any] | None:
        doc = self.store.get(invite_id)
        if not doc or doc.get("agencyId") != agency_id:
            return None
        return doc

    def create(self, token_hash: str, data: dict[str, Any]) -> dict[str, Any]:
        now = server_now()
        record = {
            "id": token_hash,
            "createdAt": now,
            "updatedAt": now,
            "schemaVersion": SCHEMA_VERSION,
            **data,
        }
        self.store[token_hash] = record
        return record

    def list_by_agency(
        self, agency_id: str, *, status: str | None = None, cursor: str | None = None, limit: int = 25
    ) -> tuple[list[dict[str, Any]], str | None]:
        import base64

        pairs = [
            (i, d)
            for i, d in _sorted_by_created(self.store)
            if d.get("agencyId") == agency_id and (status is None or d.get("status") == status)
        ]
        start = 0
        if cursor:
            raw = base64.urlsafe_b64decode(cursor.encode()).decode()
            for idx, (i, _) in enumerate(pairs):
                if i == raw:
                    start = idx + 1
                    break
        page = pairs[start : start + limit]
        next_cursor = (
            base64.urlsafe_b64encode(page[-1][0].encode()).decode() if len(page) == limit else None
        )
        return [d for _, d in page], next_cursor

    def consume(self, token_hash: str, *, uid: str, agency_id: str) -> dict[str, Any]:
        doc = self.store.get(token_hash)
        if doc is None:
            raise AppError("INVITE_NOT_FOUND", "This invite link is invalid or has expired.", 404)
        if doc.get("status") != "pending" or doc.get("agencyId") != agency_id:
            raise AppError("INVITE_NOT_USABLE", "This invite link is invalid or has expired.", 410)
        now = server_now()
        doc.update({"status": "used", "usedBy": uid, "usedAt": now, "updatedAt": now})
        return dict(doc)

    def revoke(self, invite_id: str, *, agency_id: str) -> dict[str, Any]:
        doc = self.store.get(invite_id)
        if doc is None:
            raise AppError("INVITE_NOT_FOUND", "Invite not found.", 404)
        if doc.get("agencyId") != agency_id:
            raise AppError("INVITE_NOT_FOUND", "Invite not found.", 404)
        if doc.get("status") != "pending":
            raise AppError("INVITE_NOT_USABLE", "Only pending invites can be revoked.", 409)
        now = server_now()
        doc.update({"status": "revoked", "revokedAt": now, "updatedAt": now})
        return dict(doc)


class FakeAuditRepository:
    def __init__(self) -> None:
        self.platform_logs: list[dict[str, Any]] = []
        self.activity_logs: dict[str, list[dict[str, Any]]] = {}

    def append_platform(self, entry: dict[str, Any]) -> str:
        log_id = new_doc_id()
        self.platform_logs.append({"id": log_id, "createdAt": server_now(), **entry})
        return log_id

    def append_activity(self, agency_id: str, entry: dict[str, Any]) -> str:
        log_id = new_doc_id()
        self.activity_logs.setdefault(agency_id, []).append(
            {"id": log_id, "agencyId": agency_id, "createdAt": server_now(), **entry}
        )
        return log_id

    def list_platform(
        self, *, cursor: str | None = None, limit: int = 25, action: str | None = None
    ) -> tuple[list[dict[str, Any]], str | None]:
        rows = [e for e in reversed(self.platform_logs) if action is None or e.get("action") == action]
        page = rows[:limit]
        next_cursor = None
        if len(rows) > limit:
            import base64

            next_cursor = base64.urlsafe_b64encode(page[-1]["id"].encode()).decode()
        return page, next_cursor

    def list_activity(
        self, agency_id: str, *, cursor: str | None = None, limit: int = 25
    ) -> tuple[list[dict[str, Any]], str | None]:
        rows = list(reversed(self.activity_logs.get(agency_id, [])))
        return rows[:limit], None


class FakePlatformRepository:
    def __init__(self) -> None:
        self.settings: dict[str, Any] = {
            "id": "global",
            "manualAgencyApproval": False,
            "signupsEnabled": True,
            "maintenanceBannerEnabled": False,
            "maintenanceBannerMessage": "",
            "usageWarningThresholdPct": 80,
            "defaultServices": [],
            "schemaVersion": SCHEMA_VERSION,
        }
        self.usage: dict[str, dict[str, Any]] = {}
        self.client_counts: dict[str, int] = {}

    def get_settings(self) -> dict[str, Any]:
        return dict(self.settings)

    def update_settings(self, fields: dict[str, Any], *, actor_uid: str) -> dict[str, Any]:
        self.settings.update(fields, updatedBy=actor_uid, updatedAt=server_now())
        return dict(self.settings)

    def get_usage(self, date: str) -> dict[str, Any] | None:
        return self.usage.get(date)

    def count_clients(self, agency_id: str) -> int:
        return self.client_counts.get(agency_id, 0)


class FakeTokenVerifier:
    """Maps opaque test tokens to VerifiedUser records, like Firebase ID tokens."""

    def __init__(self) -> None:
        self.tokens: dict[str, VerifiedUser] = {}
        self.revoked: set[str] = set()

    def issue(
        self,
        uid: str,
        *,
        email: str | None = None,
        email_verified: bool = True,
        role: str | None = None,
        agency_id: str | None = None,
        disabled: bool = False,
    ) -> str:
        token = f"test-token-{uid}-{len(self.tokens) + 1}"
        self.tokens[token] = VerifiedUser(
            uid=uid,
            email=email or f"{uid}@example.com",
            email_verified=email_verified,
            role=role,
            agency_id=agency_id,
            disabled=disabled,
        )
        return token

    def set_claims_for(self, token: str, role: str | None, agency_id: str | None) -> None:
        user = self.tokens[token]
        self.tokens[token] = VerifiedUser(
            uid=user.uid,
            email=user.email,
            email_verified=user.email_verified,
            role=role,
            agency_id=agency_id,
            disabled=user.disabled,
        )

    def verify(self, token: str, *, check_revoked: bool = False) -> VerifiedUser:
        user = self.tokens.get(token)
        if user is None:
            raise AppError("INVALID_TOKEN", "Authentication failed.", 401)
        if check_revoked and user.uid in self.revoked:
            raise AppError("TOKEN_REVOKED", "Session is no longer valid. Please sign in again.", 401)
        return user


class FakeClaimsManager:
    """Mirrors Firebase: set_claims updates what verify() returns for that uid."""

    def __init__(self, verifier: FakeTokenVerifier) -> None:
        self.verifier = verifier
        self.calls: list[tuple[str, str, str | None, bool]] = []
        self.revocations: list[str] = []

    def set_claims(self, uid: str, role: str, agency_id: str | None, *, disabled: bool = False) -> None:
        if role not in {"superAdmin", "agencyAdmin", "employee", "client"}:
            raise AppError("INTERNAL_ERROR", "Could not complete the request.", 500)
        self.calls.append((uid, role, agency_id, disabled))
        for token, user in list(self.verifier.tokens.items()):
            if user.uid == uid:
                self.verifier.tokens[token] = VerifiedUser(
                    uid=uid,
                    email=user.email,
                    email_verified=user.email_verified,
                    role=role,
                    agency_id=agency_id,
                    disabled=disabled,
                )

    def clear_claims(self, uid: str) -> None:
        for token, user in list(self.verifier.tokens.items()):
            if user.uid == uid:
                self.verifier.tokens[token] = VerifiedUser(
                    uid=uid,
                    email=user.email,
                    email_verified=user.email_verified,
                    role=None,
                    agency_id=None,
                    disabled=user.disabled,
                )

    def revoke_sessions(self, uid: str) -> None:
        self.revocations.append(uid)
        self.verifier.revoked.add(uid)


def make_user_doc(
    uid: str,
    *,
    agency_id: str | None,
    role: str,
    email: str | None = None,
    status: str = "active",
    permissions: dict[str, bool] | None = None,
    **extra: Any,
) -> dict[str, Any]:
    now = datetime.now(UTC)
    return {
        "id": uid,
        "uid": uid,
        "email": email or f"{uid}@example.com",
        "displayName": uid.title(),
        "role": role,
        "agencyId": agency_id,
        "status": status,
        "permissions": permissions or {},
        "emailVerified": True,
        "mfaEnabled": False,
        "createdAt": now,
        "updatedAt": now,
        "schemaVersion": SCHEMA_VERSION,
        **extra,
    }


def make_agency_doc(
    agency_id: str, *, status: str = "active", name: str = "Acme Agency", owner_id: str = "owner"
) -> dict[str, Any]:
    now = datetime.now(UTC)
    return {
        "id": agency_id,
        "name": name,
        "ownerId": owner_id,
        "status": status,
        "plan": "free",
        "limits": {"maxEmployees": 5, "maxClients": 10},
        "createdAt": now,
        "updatedAt": now,
        "schemaVersion": SCHEMA_VERSION,
        "isDeleted": False,
    }


def future_delta(**kwargs: int) -> datetime:
    return datetime.now(UTC) + timedelta(**kwargs)


# ---- Phase 2: clients & services -------------------------------------------


class FakeClientRepository:
    """In-memory ClientRepository: {agency_id: {client_id: record}}."""

    def __init__(self) -> None:
        self.store: dict[str, dict[str, dict[str, Any]]] = {}

    def _bucket(self, agency_id: str) -> dict[str, dict[str, Any]]:
        return self.store.setdefault(agency_id, {})

    def create(self, agency_id: str, data: dict[str, Any], *, client_id: str) -> Any:
        from app.models.client import Client

        now = server_now()
        record = {
            **data,
            "agencyId": agency_id,
            "createdAt": now,
            "updatedAt": now,
            "deletedAt": None,
            "deletedBy": None,
            "isDeleted": False,
            "schemaVersion": SCHEMA_VERSION,
        }
        self._bucket(agency_id)[client_id] = record
        return Client.from_record(client_id, record)

    def get(self, agency_id: str, client_id: str) -> Any:
        from app.models.client import Client

        rec = self._bucket(agency_id).get(client_id)
        return Client.from_record(client_id, rec) if rec else None

    def require(self, agency_id: str, client_id: str) -> Any:
        found = self.get(agency_id, client_id)
        if found is None:
            raise AppError("CLIENT_NOT_FOUND", "Client not found.", 404)
        return found

    def update(self, agency_id: str, client_id: str, changes: dict[str, Any]) -> Any:
        self.require(agency_id, client_id)
        self._bucket(agency_id)[client_id].update({**changes, "updatedAt": server_now()})
        return self.get(agency_id, client_id)

    def soft_delete(self, agency_id: str, client_id: str, *, actor_uid: str) -> None:
        self.require(agency_id, client_id)
        self._bucket(agency_id)[client_id].update(
            {"isDeleted": True, "deletedAt": server_now(), "deletedBy": actor_uid}
        )

    def restore(self, agency_id: str, client_id: str) -> None:
        self.require(agency_id, client_id)
        self._bucket(agency_id)[client_id].update(
            {"isDeleted": False, "deletedAt": None, "deletedBy": None}
        )

    def list(
        self,
        agency_id: str,
        *,
        status: str | None = None,
        q: str | None = None,
        include_deleted: bool = False,
        cursor: str | None = None,
        limit: int = 25,
    ) -> tuple[list[Any], str | None]:
        from app.models.client import Client

        rows = list(self._bucket(agency_id).values())
        if not include_deleted:
            rows = [r for r in rows if not r.get("isDeleted")]
        if status:
            rows = [r for r in rows if r.get("status") == status]
        if q:
            rows = [r for r in rows if r.get("nameLower", "").startswith(q.lower())]
            rows.sort(key=lambda r: r.get("nameLower", ""))
            return [Client.from_record(_id_of(self._bucket(agency_id), r), r) for r in rows[:limit]], None
        rows.sort(key=lambda r: r.get("createdAt") or server_now(), reverse=True)
        start = 0
        if cursor:
            import base64

            last_id = base64.urlsafe_b64decode(cursor.encode()).decode()
            for i, r in enumerate(rows):
                if _id_of(self._bucket(agency_id), r) == last_id:
                    start = i + 1
                    break
        page = rows[start : start + limit]
        items = [Client.from_record(_id_of(self._bucket(agency_id), r), r) for r in page]
        next_cursor = None
        if len(page) == limit and start + limit < len(rows):
            import base64

            next_cursor = base64.urlsafe_b64encode(
                _id_of(self._bucket(agency_id), page[-1]).encode()
            ).decode()
        return items, next_cursor

    def count_active(self, agency_id: str) -> int:
        return sum(1 for r in self._bucket(agency_id).values() if not r.get("isDeleted"))


def _id_of(bucket: dict[str, dict[str, Any]], record: dict[str, Any]) -> str:
    for key, value in bucket.items():
        if value is record:
            return key
    return "unknown"


class FakeServiceRepository:
    """In-memory ServiceRepository: {agency_id: {service_id: record}}."""

    def __init__(self) -> None:
        self.store: dict[str, dict[str, dict[str, Any]]] = {}

    def _bucket(self, agency_id: str) -> dict[str, dict[str, Any]]:
        return self.store.setdefault(agency_id, {})

    def create(self, agency_id: str, data: dict[str, Any], *, service_id: str) -> Any:
        from app.models.service import Service

        now = server_now()
        record = {
            **data,
            "agencyId": agency_id,
            "createdAt": now,
            "updatedAt": now,
            "isDeleted": False,
            "schemaVersion": SCHEMA_VERSION,
        }
        self._bucket(agency_id)[service_id] = record
        return Service.from_record(service_id, record)

    def get(self, agency_id: str, service_id: str) -> Any:
        from app.models.service import Service

        rec = self._bucket(agency_id).get(service_id)
        return Service.from_record(service_id, rec) if rec else None

    def require(self, agency_id: str, service_id: str) -> Any:
        found = self.get(agency_id, service_id)
        if found is None:
            raise AppError("SERVICE_NOT_FOUND", "Service not found.", 404)
        return found

    def update(self, agency_id: str, service_id: str, changes: dict[str, Any]) -> Any:
        self.require(agency_id, service_id)
        self._bucket(agency_id)[service_id].update({**changes, "updatedAt": server_now()})
        return self.get(agency_id, service_id)

    def soft_delete(self, agency_id: str, service_id: str) -> None:
        self.require(agency_id, service_id)
        self._bucket(agency_id)[service_id].update({"isDeleted": True})

    def list(
        self,
        agency_id: str,
        *,
        status: str | None = None,
        include_deleted: bool = False,
        cursor: str | None = None,
        limit: int = 50,
    ) -> tuple[list[Any], str | None]:
        from app.models.service import Service

        rows = list(self._bucket(agency_id).values())
        if not include_deleted:
            rows = [r for r in rows if not r.get("isDeleted")]
        if status:
            rows = [r for r in rows if r.get("status") == status]
        rows.sort(key=lambda r: r.get("createdAt") or server_now(), reverse=True)
        page = rows[:limit]
        items = [Service.from_record(_id_of(self._bucket(agency_id), r), r) for r in page]
        return items, None
