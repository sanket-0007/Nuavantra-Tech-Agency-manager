"""In-memory fakes implementing the same interfaces as the Firestore repositories
and the Firebase auth gateway. Used by the whole API test suite so tests run
without the Firestore/Auth emulators (they run in CI for rules tests)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from typing import Any

from app.core.errors import AppError
from app.core.ids import new_doc_id
from app.core.security import VerifiedUser
from app.models.stats import AgencyStats, month_stamp, week_stamp
from app.repositories.base import SCHEMA_VERSION, server_now
from app.repositories.stats import StatsRepository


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

    def list_platform(
        self, *, cursor: str | None = None, limit: int = 50
    ) -> tuple[list[dict[str, Any]], str | None]:
        import base64

        pairs = list(_sorted_by_created(self.store))
        if cursor:
            raw = base64.urlsafe_b64decode(cursor.encode()).decode()
            start = 0
            for idx, (uid, _) in enumerate(pairs):
                if uid == raw:
                    start = idx + 1
                    break
            pairs = pairs[start:]
        page = pairs[:limit]
        next_cursor = (
            base64.urlsafe_b64encode(page[-1][0].encode()).decode() if len(pairs) > limit and page else None
        )
        return [d for _, d in page], next_cursor

    def count_all(self) -> int:
        return len(self.store)

    def count_disabled(self) -> int:
        return sum(1 for d in self.store.values() if d.get("disabled"))

    def set_notification_prefs(self, uid: str, prefs: dict[str, Any]) -> None:
        doc = self.store.setdefault(uid, {"id": uid})
        doc["notificationPrefs"] = dict(prefs)
        doc["updatedAt"] = server_now()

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
        self,
        agency_id: str,
        *,
        cursor: str | None = None,
        limit: int = 25,
        action: str | None = None,
        actor_uid: str | None = None,
    ) -> tuple[list[dict[str, Any]], str | None]:
        rows = list(reversed(self.activity_logs.get(agency_id, [])))
        if action is not None:
            rows = [e for e in rows if e.get("action") == action]
        if actor_uid is not None:
            rows = [e for e in rows if e.get("actorUid") == actor_uid]
        if cursor:
            ids = [r["id"] for r in rows]
            if cursor in ids:
                rows = rows[ids.index(cursor) + 1 :]
        page = rows[:limit]
        next_cursor = page[-1]["id"] if len(rows) > limit and page else None
        return page, next_cursor


class FakeMonthlyReportRepository:
    """In-memory monthly report plans (same API as MonthlyReportRepository)."""

    def __init__(self) -> None:
        self._docs: dict[str, dict[str, Any]] = {}

    def _key(self, agency_id: str, client_id: str, month: str) -> str:
        return f"{agency_id}/{client_id}_{month}"

    def list_plans(self, agency_id: str) -> list[dict[str, Any]]:
        prefix = f"{agency_id}/"
        return [rec for key, rec in self._docs.items() if key.startswith(prefix)]

    def get_plan(self, agency_id: str, client_id: str, month: str) -> str:
        rec = self._docs.get(self._key(agency_id, client_id, month))
        return str(rec.get("plan") or "") if rec else ""

    def save_plan(self, agency_id: str, client_id: str, month: str, plan: str) -> dict[str, Any]:
        from app.core.errors import AppError

        if len(plan) > 5000:
            raise AppError("PLAN_TOO_LONG", "Plan must be 5000 characters or fewer.", 422)
        rec = {
            "agencyId": agency_id,
            "clientId": client_id,
            "month": month,
            "plan": plan,
            "updatedAt": server_now().isoformat(),
            "schemaVersion": 1,
        }
        self._docs[self._key(agency_id, client_id, month)] = rec
        return rec


class FakeInvoiceRepository:
    """In-memory invoices subcollection (same API as InvoiceRepository)."""

    def __init__(self) -> None:
        self._docs: dict[str, dict[str, Any]] = {}

    def _bucket(self, agency_id: str) -> dict[str, dict[str, Any]]:
        return self._docs.setdefault(agency_id, {})

    def create(self, agency_id, data, *, invoice_id=None):
        from app.core.ids import new_doc_id
        from app.models.finance import Invoice

        invoice_id = invoice_id or new_doc_id()
        record = Invoice(
            id=invoice_id,
            agency_id=agency_id,
            client_id=str(data.get("clientId") or ""),
            amount=float(data.get("amount") or 0),
            issue_date=str(data.get("issueDate") or ""),
            due_date=str(data.get("dueDate") or ""),
            status=str(data.get("status") or "draft"),
            notes=str(data.get("notes") or ""),
        )
        from app.core.errors import AppError

        if record.status not in ("draft", "sent", "paid"):
            raise AppError("INVALID_STATUS", "Unknown invoice status.", 422)
        record.created_at = server_now().isoformat()
        record.updated_at = record.created_at
        if record.status == "paid":
            record.paid_at = record.created_at
        self._bucket(agency_id)[invoice_id] = record.to_record()
        return record

    def get(self, agency_id, invoice_id):
        from app.models.finance import Invoice

        rec = self._bucket(agency_id).get(invoice_id)
        return Invoice.from_record(invoice_id, rec) if rec else None

    def require(self, agency_id, invoice_id):
        from app.core.errors import AppError

        found = self.get(agency_id, invoice_id)
        if found is None:
            raise AppError("INVOICE_NOT_FOUND", "Invoice not found.", 404)
        return found

    def update(self, agency_id, invoice_id, changes):
        from app.core.errors import AppError

        invoice = self.require(agency_id, invoice_id)
        rec = self._bucket(agency_id)[invoice_id]
        if "status" in changes:
            status = str(changes["status"])
            if status not in ("draft", "sent", "paid"):
                raise AppError("INVALID_STATUS", "Unknown invoice status.", 422)
            rec["status"] = status
            if status == "paid" and not invoice.paid_at:
                rec["paidAt"] = server_now().isoformat()
            if status != "paid":
                rec["paidAt"] = None
        for key in ("amount", "issueDate", "dueDate", "notes", "clientId"):
            if key in changes:
                rec[key] = changes[key]
        rec["updatedAt"] = server_now().isoformat()
        return self.require(agency_id, invoice_id)

    def delete(self, agency_id, invoice_id) -> None:
        self.require(agency_id, invoice_id)
        self._bucket(agency_id).pop(invoice_id, None)

    def list_invoices(self, agency_id, *, status=None, client_id=None,
                      cursor=None, limit=50):
        from datetime import UTC, datetime

        from app.models.finance import Invoice

        today = datetime.now(UTC).date().isoformat()
        invoices = [
            Invoice.from_record(iid, rec)
            for iid, rec in self._bucket(agency_id).items()
        ]
        if client_id:
            invoices = [i for i in invoices if i.client_id == client_id]
        invoices.sort(key=lambda i: (i.due_date, i.id), reverse=True)
        if status:
            invoices = [i for i in invoices if i.effective_status(today) == status]
        return invoices[:limit], None


class FakeStatsRepository(StatsRepository):
    """In-memory `stats/current` doc — real reconcile math, no Firestore.

    Subclasses the production repo and overrides only storage: every
    apply_*/bump method runs its real `apply(stats)` closure against a
    dict of AgencyStats docs, so unit tests assert the same math the
    emulator integration tests prove end-to-end.
    """

    def __init__(self) -> None:  # noqa: D107 - never touch the real client
        self._docs: dict[str, Any] = {}
        self.rebuild_calls: list[str] = []

    def get(self, agency_id: str):  # type: ignore[override]
        stats = self._docs.get(agency_id)
        # fresh copy semantics: callers must not mutate the stored doc
        if stats is None:
            return None
        return AgencyStats.from_record(stats.to_record())

    def save(self, agency_id: str, stats) -> None:  # type: ignore[override]
        self._docs[agency_id] = AgencyStats.from_record(stats.to_record())

    def _mutate(self, agency_id: str, apply):  # type: ignore[override]
        stats = self._docs.get(agency_id)
        if stats is None:
            stats = AgencyStats()
            self._docs[agency_id] = stats
        apply(stats)
        stats.updated_at = server_now().isoformat()
        return stats

    def rebuild(self, agency_id: str):  # type: ignore[override]
        # Unit tests have no Firestore to stream; rebuild = keep whatever the
        # bumps accumulated (or an empty stamped doc). Source-of-truth rebuild
        # is proven by the emulator integration tests.
        self.rebuild_calls.append(agency_id)
        stats = self._docs.get(agency_id) or AgencyStats()
        stats.week_stamp = week_stamp()
        stats.month_stamp = month_stamp()
        self._docs[agency_id] = stats
        return stats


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
            "defaultTemplates": [],
            "schemaVersion": SCHEMA_VERSION,
        }
        self.usage: dict[str, dict[str, Any]] = {}
        self.client_counts: dict[str, int] = {}
        self.group_counts: dict[str, int] = {}
        self.announcements: list[dict[str, Any]] = []
        self.usage_bumps: list[dict[str, Any]] = []

    def get_settings(self) -> dict[str, Any]:
        return dict(self.settings)

    def update_settings(self, fields: dict[str, Any], *, actor_uid: str) -> dict[str, Any]:
        self.settings.update(fields, updatedBy=actor_uid, updatedAt=server_now())
        return dict(self.settings)

    def get_usage(self, date: str) -> dict[str, Any] | None:
        return self.usage.get(date)

    def count_clients(self, agency_id: str) -> int:
        return self.client_counts.get(agency_id, 0)

    def count_collection_group(self, name: str) -> int:
        return int(self.group_counts.get(name, 0))

    def bump_usage(self, date: str, *, requests: int, reads: int, writes: int) -> None:
        if requests <= 0 and reads <= 0 and writes <= 0:
            return
        self.usage_bumps.append(
            {"date": date, "requests": requests, "reads": reads, "writes": writes}
        )
        doc = self.usage.setdefault(date, {"date": date})
        doc["apiRequests"] = int(doc.get("apiRequests", 0)) + requests
        doc["estimatedReads"] = int(doc.get("estimatedReads", 0)) + reads
        doc["estimatedWrites"] = int(doc.get("estimatedWrites", 0)) + writes

    # -------------------------------------------------- announcements (in-memory)
    def list_announcements(
        self, *, cursor: str | None = None, limit: int = 25, enabled_only: bool = False
    ) -> tuple[list[dict[str, Any]], str | None]:
        rows = list(reversed(self.announcements))
        if enabled_only:
            rows = [r for r in rows if r.get("enabled")]
        if cursor:
            ids = [r["id"] for r in rows]
            if cursor in ids:
                rows = rows[ids.index(cursor) + 1 :]
        page = rows[:limit]
        next_cursor = page[-1]["id"] if len(rows) > limit and page else None
        return page, next_cursor

    def create_announcement(self, data: dict[str, Any]) -> dict[str, Any]:
        from app.core.ids import new_doc_id

        ann_id = new_doc_id()
        now = server_now()
        record = {"id": ann_id, "createdAt": now, "updatedAt": now, **data}
        self.announcements.append(record)
        return dict(record)

    def update_announcement(self, ann_id: str, fields: dict[str, Any]) -> dict[str, Any]:
        from app.core.errors import AppError

        for rec in self.announcements:
            if rec["id"] == ann_id:
                rec.update(fields, updatedAt=server_now())
                return dict(rec)
        raise AppError("NOT_FOUND", "Announcement not found.", 404)

    def delete_announcement(self, ann_id: str) -> None:
        from app.core.errors import AppError

        before = len(self.announcements)
        self.announcements = [r for r in self.announcements if r["id"] != ann_id]
        if len(self.announcements) == before:
            raise AppError("NOT_FOUND", "Announcement not found.", 404)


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
        import time as _time

        token = f"test-token-{uid}-{len(self.tokens) + 1}"
        self.tokens[token] = VerifiedUser(
            uid=uid,
            email=email or f"{uid}@example.com",
            email_verified=email_verified,
            role=role,
            agency_id=agency_id,
            disabled=disabled,
            # fresh credential by default — re-auth-gated routes accept it
            auth_time=_time.time(),
        )
        return token

    def set_auth_time(self, token: str, seconds_ago: float | None) -> None:
        """Simulate an old (or missing) credential for re-auth tests."""
        import time as _time

        user = self.tokens[token]
        self.tokens[token] = VerifiedUser(
            uid=user.uid,
            email=user.email,
            email_verified=user.email_verified,
            role=user.role,
            agency_id=user.agency_id,
            disabled=user.disabled,
            auth_time=None if seconds_ago is None else _time.time() - seconds_ago,
        )

    def set_claims_for(self, token: str, role: str | None, agency_id: str | None) -> None:
        user = self.tokens[token]
        self.tokens[token] = VerifiedUser(
            uid=user.uid,
            email=user.email,
            email_verified=user.email_verified,
            role=role,
            agency_id=agency_id,
            disabled=user.disabled,
            auth_time=user.auth_time,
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
    agency_id: str | None = None,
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
    agency_id: str,
    *,
    status: str = "active",
    name: str = "Acme Agency",
    owner_id: str = "owner",
    **extra: Any,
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
        **extra,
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


# ---- Phase 2: tasks & kanban board -----------------------------------------


class FakeBoardRepository:
    def __init__(self) -> None:
        self.store: dict[str, dict[str, Any]] = {}

    def get(self, agency_id: str):
        from app.models.task import BoardConfig

        rec = self.store.get(agency_id)
        if rec is None:
            return BoardConfig.default(agency_id)
        return BoardConfig.from_record(agency_id, rec)

    def save(self, agency_id: str, board) -> None:
        board.updated_at = server_now()
        self.store[agency_id] = board.to_record()
        return board


class FakeTaskRepository:
    """In-memory TaskRepository mirroring versioning/move/comment semantics."""

    def __init__(self) -> None:
        self.store: dict[str, dict[str, dict[str, Any]]] = {}
        self._seq = 0

    def _bucket(self, agency_id: str) -> dict[str, dict[str, Any]]:
        return self.store.setdefault(agency_id, {})

    def _next_id(self) -> str:
        self._seq += 1
        return f"task-{self._seq:04d}"

    def create(self, agency_id: str, data: dict[str, Any], *, task_id: str | None = None):
        from app.models.task import Task

        task_id = task_id or self._next_id()
        now = server_now()
        record = {
            **data,
            "agencyId": agency_id,
            "position": float(data.get("position") or 1_000_000 + self._seq),
            "versions": [],
            "version": 1,
            "createdAt": now,
            "updatedAt": now,
            "completedAt": None,
            "isDeleted": False,
            "schemaVersion": 1,
        }
        self._bucket(agency_id)[task_id] = record
        return Task.from_record(task_id, record)

    def get(self, agency_id: str, task_id: str):
        from app.models.task import Task

        rec = self._bucket(agency_id).get(task_id)
        return Task.from_record(task_id, rec) if rec else None

    def require(self, agency_id: str, task_id: str):
        found = self.get(agency_id, task_id)
        if found is None:
            raise AppError("TASK_NOT_FOUND", "Task not found.", 404)
        return found

    def update(self, agency_id, task_id, changes, *, actor_uid, expected_version=None,
               extra_version_fields=None):
        from app.models.task import Task

        existing = self.require(agency_id, task_id)
        if expected_version is not None and existing.version != expected_version:
            raise AppError("VERSION_CONFLICT", "stale", 409)
        now = server_now()
        entry = {"at": now.isoformat(), "by": actor_uid,
                 "changes": {k: str(getattr(existing, k, "-")) for k in changes}}
        versions = (existing.versions + [entry])[-50:]
        self._bucket(agency_id)[task_id].update(
            {**changes, "versions": versions, "version": existing.version + 1,
             "updatedAt": now, **(extra_version_fields or {})}
        )
        return Task.from_record(task_id, self._bucket(agency_id)[task_id])

    def soft_delete(self, agency_id, task_id) -> None:
        self.require(agency_id, task_id)
        self._bucket(agency_id)[task_id].update({"isDeleted": True})

    def move(self, agency_id, task_id, *, status_key, position, actor_uid,
             expected_version=None):
        from app.models.task import Task

        existing = self.require(agency_id, task_id)
        if expected_version is not None and existing.version != expected_version:
            raise AppError("VERSION_CONFLICT", "stale", 409)
        now = server_now()
        completed = now if (status_key == "done" and existing.status_key != "done") else (
            None if status_key != "done" else existing.completed_at
        )
        entry = {"at": now.isoformat(), "by": actor_uid,
                 "changes": {"statusKey": existing.status_key}}
        self._bucket(agency_id)[task_id].update(
            {"statusKey": status_key,
             "position": float(position) if position is not None else 2_000_000 + self._seq,
             "completedAt": completed,
             "versions": (existing.versions + [entry])[-50:],
             "version": existing.version + 1,
             "updatedAt": now}
        )
        return Task.from_record(task_id, self._bucket(agency_id)[task_id])

    def board(self, agency_id, *, limit: int = 500):
        from app.models.task import Task

        rows = [r for r in self._bucket(agency_id).values() if not r.get("isDeleted")]
        rows.sort(key=lambda r: float(r.get("position", 0)))
        return [Task.from_record(_id_of(self._bucket(agency_id), r), r) for r in rows[:limit]]

    def list_tasks(self, agency_id, *, status=None, assignee=None, client_id=None,
                   cursor=None, limit=50):
        rows = [r for r in self._bucket(agency_id).values() if not r.get("isDeleted")]
        if status:
            rows = [r for r in rows if r.get("statusKey") == status]
        if assignee:
            rows = [r for r in rows if r.get("assigneeUid") == assignee]
        if client_id:
            rows = [r for r in rows if r.get("clientId") == client_id]
        rows.sort(key=lambda r: float(r.get("position", 0)))
        from app.models.task import Task

        page = rows[:limit]
        return [Task.from_record(_id_of(self._bucket(agency_id), r), r) for r in page], None

    def overdue(self, agency_id, *, today, limit=20):
        """Visible tasks with dueDate <= today, excluding done (real semantics)."""
        from app.models.task import Task

        rows = [
            r for r in self._bucket(agency_id).values()
            if not r.get("isDeleted")
            and r.get("dueDate")
            and str(r.get("dueDate")) <= today
            and r.get("statusKey") != "done"
        ]
        rows.sort(key=lambda r: str(r.get("dueDate")))
        return [Task.from_record(_id_of(self._bucket(agency_id), r), r) for r in rows[:limit]]

    def assign(self, agency_id, task_id, *, assignee_uid, actor_uid):
        return self.update(agency_id, task_id, {"assigneeUid": assignee_uid},
                           actor_uid=actor_uid)

    def bulk_assign(self, agency_id, task_ids, *, assignee_uid, actor_uid):
        out = []
        for tid in task_ids:
            if self.get(agency_id, tid) is not None:
                self.assign(agency_id, tid, assignee_uid=assignee_uid, actor_uid=actor_uid)
                out.append(tid)
        return out

    def list_comments(self, agency_id, task_id):
        from app.models.task import TaskComment

        self.require(agency_id, task_id)
        bucket = self._bucket(agency_id).setdefault(task_id + ":comments", {})
        return [TaskComment.from_record(k, v) for k, v in sorted(bucket.items())]

    def add_comment(self, agency_id, task_id, *, author_uid, author_name, body):
        from app.models.task import TaskComment

        self.require(agency_id, task_id)
        cid = self._next_id()
        record = TaskComment(id=cid, author_uid=author_uid, author_name=author_name,
                             body=body, created_at=server_now()).to_record()
        self._bucket(agency_id).setdefault(task_id + ":comments", {})[cid] = record
        return TaskComment.from_record(cid, record)

    def delete_comment(self, agency_id, task_id, comment_id):
        from app.models.task import TaskComment

        bucket = self._bucket(agency_id).get(task_id + ":comments", {})
        rec = bucket.pop(comment_id, None)
        if rec is None:
            raise AppError("COMMENT_NOT_FOUND", "Comment not found.", 404)
        return TaskComment.from_record(comment_id, rec)

    def set_checklist(self, agency_id, task_id, items, *, actor_uid):

        normalized = [
            {"id": it.get("id") or self._next_id(), "text": str(it.get("text", ""))[:500],
             "done": bool(it.get("done", False))}
            for it in items if str(it.get("text", "")).strip()
        ][:200]
        updated = self.update(agency_id, task_id, {"checklist": normalized}, actor_uid=actor_uid)
        return updated

    def count_by_assignee(self, agency_id, assignee_uid) -> int:
        rows = [
            r for r in self._bucket(agency_id).values()
            if not r.get("isDeleted") and r.get("assigneeUid") == assignee_uid
            and r.get("statusKey") != "done"
        ]
        return len(rows)


class FakeTaskTemplateRepository:
    def __init__(self) -> None:
        self.store: dict[str, dict[str, dict[str, Any]]] = {}
        self._seq = 0

    def _bucket(self, agency_id: str) -> dict[str, dict[str, Any]]:
        return self.store.setdefault(agency_id, {})

    def create(self, agency_id, data, *, template_id):
        from app.models.task_template import TaskTemplate

        self._seq += 1
        template_id = template_id or f"tpl-{self._seq:04d}"
        now = server_now()
        record = {**data, "agencyId": agency_id, "createdAt": now, "updatedAt": now,
                  "schemaVersion": 1}
        self._bucket(agency_id)[template_id] = record
        return TaskTemplate.from_record(template_id, record)

    def get(self, agency_id, template_id):
        from app.models.task_template import TaskTemplate

        rec = self._bucket(agency_id).get(template_id)
        return TaskTemplate.from_record(template_id, rec) if rec else None

    def require(self, agency_id, template_id):
        found = self.get(agency_id, template_id)
        if found is None:
            raise AppError("TEMPLATE_NOT_FOUND", "Template not found.", 404)
        return found

    def update(self, agency_id, template_id, changes):
        self.require(agency_id, template_id)
        self._bucket(agency_id)[template_id].update({**changes, "updatedAt": server_now()})
        return self.get(agency_id, template_id)

    def delete(self, agency_id, template_id) -> None:
        self.require(agency_id, template_id)
        self._bucket(agency_id).pop(template_id)

    def list(self, agency_id, *, cursor=None, limit=50):
        from app.models.task_template import TaskTemplate

        rows = list(self._bucket(agency_id).values())
        rows.sort(key=lambda r: r.get("createdAt") or server_now(), reverse=True)
        items = [
            TaskTemplate.from_record(_id_of(self._bucket(agency_id), r), r)
            for r in rows[:limit]
        ]
        return items, None


# ---- Phase 2: presence & notifications -------------------------------------


class FakePresenceRepository:
    def __init__(self) -> None:
        self.store: dict[str, dict[str, dict[str, Any]]] = {}

    def set_status(self, agency_id, uid, *, status, display_name=None, task_id=None):
        if status not in ("working", "paused", "offline"):
            raise ValueError(f"invalid presence status: {status}")
        payload = {"uid": uid, "status": status, "updatedAt": server_now(),
                   "displayName": display_name, "taskId": task_id}
        self.store.setdefault(agency_id, {})[uid] = payload
        return payload

    def list_agency(self, agency_id):
        rows = list(self.store.get(agency_id, {}).values())
        rows.sort(key=lambda r: str(r.get("updatedAt") or ""), reverse=True)
        return [dict(r) for r in rows]

    def get(self, agency_id, uid):
        rec = self.store.get(agency_id, {}).get(uid)
        return dict(rec) if rec else None


class FakeNotificationRepository:
    def __init__(self) -> None:
        self.store: dict[str, dict[str, dict[str, Any]]] = {}
        self._seq = 0

    def _bucket(self, agency_id):
        return self.store.setdefault(agency_id, {})

    def create(self, agency_id, *, recipient_id, type, title, body="", link=None,
               actor_uid=None):
        if not recipient_id:
            raise ValueError("notification needs a recipient")
        self._seq += 1
        nid = f"notif-{self._seq:04d}"
        record = {"recipientId": recipient_id, "type": type, "title": title[:200],
                  "body": body[:500], "link": link, "actorUid": actor_uid,
                  "read": False, "createdAt": server_now()}
        self._bucket(agency_id)[nid] = record
        return {"id": nid, **record}

    def list_for(self, agency_id, recipient_id, *, unread_only=False, limit=50):
        pairs = [(k, v) for k, v in self._bucket(agency_id).items()
                 if v["recipientId"] == recipient_id]
        if unread_only:
            pairs = [(k, v) for k, v in pairs if not v["read"]]
        pairs.sort(key=lambda kv: kv[1].get("createdAt") or server_now(), reverse=True)
        return [{"id": k, **v} for k, v in pairs[:limit]]

    def unread_count(self, agency_id, recipient_id) -> int:
        return sum(1 for r in self._bucket(agency_id).values()
                   if r["recipientId"] == recipient_id and not r["read"])

    def mark_read(self, agency_id, recipient_id, notification_id):
        rec = self._bucket(agency_id).get(notification_id)
        if rec is None or rec["recipientId"] != recipient_id:
            raise AppError("NOTIFICATION_NOT_FOUND", "Notification not found.", 404)
        rec["read"] = True

    def mark_all_read(self, agency_id, recipient_id) -> int:
        count = 0
        for rec in self._bucket(agency_id).values():
            if rec["recipientId"] == recipient_id and not rec["read"]:
                rec["read"] = True
                count += 1
        return count


# ---- Phase 3: approvals -----------------------------------------------------


class FakeApprovalRepository:
    def __init__(self) -> None:
        self.store: dict[str, dict[str, dict[str, Any]]] = {}
        self._seq = 0

    def _bucket(self, agency_id: str) -> dict[str, dict[str, Any]]:
        return self.store.setdefault(agency_id, {})

    def create(self, agency_id, data, *, approval_id):
        from app.models.approval import Approval

        self._seq += 1
        approval_id = approval_id or f"appr-{self._seq:04d}"
        now = server_now()
        record = {**data, "agencyId": agency_id,
                  "response": data.get("response", "pending"),
                  "feedback": data.get("feedback", ""),
                  "respondedAt": data.get("respondedAt"),
                  "createdAt": now, "updatedAt": now, "schemaVersion": 1}
        self._bucket(agency_id)[approval_id] = record
        return Approval.from_record(approval_id, record)

    def get(self, agency_id, approval_id):
        from app.models.approval import Approval

        rec = self._bucket(agency_id).get(approval_id)
        return Approval.from_record(approval_id, rec) if rec else None

    def require(self, agency_id, approval_id):
        found = self.get(agency_id, approval_id)
        if found is None:
            raise AppError("APPROVAL_NOT_FOUND", "Approval not found.", 404)
        return found

    def update(self, agency_id, approval_id, changes):
        self.require(agency_id, approval_id)
        self._bucket(agency_id)[approval_id].update({**changes, "updatedAt": server_now()})
        return self.get(agency_id, approval_id)

    def delete(self, agency_id, approval_id) -> None:
        self.require(agency_id, approval_id)
        self._bucket(agency_id).pop(approval_id)

    def list(self, agency_id, *, response=None, client_id=None, cursor=None, limit=25):
        from app.models.approval import Approval

        rows = list(self._bucket(agency_id).values())
        if response:
            rows = [r for r in rows if r.get("response") == response]
        if client_id:
            rows = [r for r in rows if r.get("clientId") == client_id]
        rows.sort(key=lambda r: str(r.get("sentAt") or ""), reverse=True)
        page = rows[:limit]
        items = [Approval.from_record(_id_of(self._bucket(agency_id), r), r) for r in page]
        next_cursor = None
        if len(page) == limit and len(rows) > limit:
            import base64

            next_cursor = base64.urlsafe_b64encode(
                _id_of(self._bucket(agency_id), page[-1]).encode()
            ).decode()
        return items, next_cursor

    def stats(self, agency_id):
        from app.models.approval import RESPONDED

        rows = list(self._bucket(agency_id).values())
        by_response = {"pending": 0, "approved": 0, "changes_requested": 0, "no_response": 0}
        turnarounds: list[int] = []
        pending_waiting: list[int] = []
        for rec in rows:
            from app.models.approval import Approval

            a = Approval.from_record("x", rec)
            by_response[a.response] = by_response.get(a.response, 0) + 1
            if a.response in RESPONDED:
                ta = a.turnaround_days
                if ta is not None:
                    turnarounds.append(ta)
            elif a.response == "pending":
                pending_waiting.append(a.days_waiting)
        return {
            "total": len(rows),
            "byResponse": by_response,
            "avgTurnaroundDays": round(sum(turnarounds) / len(turnarounds), 1)
            if turnarounds else None,
            "maxTurnaroundDays": max(turnarounds) if turnarounds else None,
            "pendingCount": by_response["pending"],
            "longestPendingDays": max(pending_waiting) if pending_waiting else 0,
            "pendingOver3Days": sum(1 for d in pending_waiting if d > 3),
        }


# ---- Phase 3: metrics -------------------------------------------------------


class FakeMetricRepository:
    """In-memory metrics with row-hash dedup, batch undo and aggregation."""

    def __init__(self) -> None:
        self.store: dict[str, dict[str, dict[str, Any]]] = {}
        self._seq = 0

    def _bucket(self, agency_id: str) -> dict[str, dict[str, Any]]:
        return self.store.setdefault(agency_id, {})

    def create(self, agency_id, *, client_id, platform, date, counters, category,
               source="manual", created_by="", import_batch_id=None, metric_id=None):
        from app.models.metric import MetricRecord, row_hash

        digest = row_hash(agency_id, client_id, platform, date, counters)
        for rec in self._bucket(agency_id).values():
            if rec.get("rowHash") == digest:
                return MetricRecord.from_record("dup", rec), False
        self._seq += 1
        metric_id = metric_id or f"met-{self._seq:05d}"
        record = {
            "agencyId": agency_id, "clientId": client_id, "platform": platform,
            "category": category, "date": date,
            "counters": {k: float(counters.get(k, 0) or 0)
                         for k in ("impressions", "clicks", "spend", "conversions",
                                   "leads", "revenue", "sessions")},
            "rowHash": digest, "importBatchId": import_batch_id, "source": source,
            "createdBy": created_by, "createdAt": server_now(), "schemaVersion": 1,
        }
        self._bucket(agency_id)[metric_id] = record
        return MetricRecord.from_record(metric_id, record), True

    def get(self, agency_id, metric_id):
        from app.models.metric import MetricRecord

        rec = self._bucket(agency_id).get(metric_id)
        return MetricRecord.from_record(metric_id, rec) if rec else None

    def delete(self, agency_id, metric_id) -> None:
        if metric_id not in self._bucket(agency_id):
            raise AppError("METRIC_NOT_FOUND", "Metric not found.", 404)
        self._bucket(agency_id).pop(metric_id)

    def delete_batch(self, agency_id, import_batch_id) -> int:
        bucket = self._bucket(agency_id)
        doomed = [k for k, r in bucket.items()
                  if r.get("importBatchId") == import_batch_id]
        for k in doomed:
            bucket.pop(k)
        return len(doomed)

    def list_metrics(self, agency_id, *, client_id=None, platform=None,
                     category=None, date_from=None, date_to=None,
                     cursor=None, limit=50):
        from app.models.metric import MetricRecord

        rows = list(self._bucket(agency_id).values())
        if client_id:
            rows = [r for r in rows if r.get("clientId") == client_id]
        if platform:
            rows = [r for r in rows if r.get("platform") == platform]
        if category:
            rows = [r for r in rows if r.get("category") == category]
        if date_from:
            rows = [r for r in rows if str(r.get("date", "")) >= date_from]
        if date_to:
            rows = [r for r in rows if str(r.get("date", "")) <= date_to]
        rows.sort(key=lambda r: (str(r.get("date", "")), r.get("clientId", "")),
                  reverse=True)
        page = rows[:limit]
        items = [MetricRecord.from_record(_id_of(self._bucket(agency_id), r), r)
                 for r in page]
        next_cursor = None
        if len(page) == limit and len(rows) > limit:
            import base64

            next_cursor = base64.urlsafe_b64encode(
                _id_of(self._bucket(agency_id), page[-1]).encode()
            ).decode()
        return items, next_cursor

    def list_batch(self, agency_id, import_batch_id):
        from app.models.metric import MetricRecord

        return [
            MetricRecord.from_record(k, r)
            for k, r in self._bucket(agency_id).items()
            if r.get("importBatchId") == import_batch_id
        ]

    def aggregate(self, agency_id, *, client_id=None, platform=None,
                  category=None, date_from=None, date_to=None, group_by="day"):
        from app.models.metric import METRIC_COUNTERS, derive_ratios

        items, _ = self.list_metrics(
            agency_id, client_id=client_id, platform=platform, category=category,
            date_from=date_from, date_to=date_to, limit=10_000,
        )
        by_period: dict[str, dict[str, float]] = {}
        by_platform: dict[str, dict[str, float]] = {}
        by_month: dict[str, dict[str, float]] = {}
        for m in items:
            period = m.date[:7] if group_by == "month" else m.date
            for target in (by_period.setdefault(period, {}),
                           by_platform.setdefault(m.platform, {}),
                           by_month.setdefault(m.date[:7], {})):
                for key in METRIC_COUNTERS:
                    target[key] = target.get(key, 0.0) + m.counters.get(key, 0.0)

        def with_ratios(t):
            out = dict(t)
            out.update(derive_ratios(t))
            return out

        months = sorted(by_month)
        mom = []
        for i, month in enumerate(months):
            entry: dict[str, Any] = {"month": month,
                                     "totals": with_ratios(by_month[month])}
            if i > 0:
                prev, cur = by_month[months[i - 1]], by_month[month]
                entry["momChangePct"] = {
                    k: (round((cur.get(k, 0) - prev.get(k, 0)) / prev[k] * 100, 1)
                        if prev.get(k) else None)
                    for k in METRIC_COUNTERS
                }
            mom.append(entry)
        return {
            "trend": [{"period": p, **with_ratios(t)}
                      for p, t in sorted(by_period.items())],
            "byPlatform": [{"platform": p, **with_ratios(t)}
                           for p, t in sorted(by_platform.items(),
                                              key=lambda kv: kv[1].get("spend", 0),
                                              reverse=True)],
            "monthOverMonth": mom,
            "rowsScanned": len(items),
        }


# ---- Phase 3: daily reports + time entries ----------------------------------


class FakeDailyReportRepository:
    def __init__(self) -> None:
        self.store: dict[str, dict[str, dict[str, Any]]] = {}
        self._seq = 0

    def _bucket(self, agency_id: str) -> dict[str, dict[str, Any]]:
        return self.store.setdefault(agency_id, {})

    def create(self, agency_id, *, author_uid, date, content, client_id=None,
               report_id=None):
        from app.models.reporting import DailyReport

        self._seq += 1
        report_id = report_id or f"rpt-{self._seq:05d}"
        now = server_now()
        record = {
            "agencyId": agency_id, "authorUid": author_uid, "date": date,
            "content": content, "clientId": client_id,
            "reviewComment": "", "reviewedBy": None, "reviewedAt": None,
            "createdAt": now, "updatedAt": now, "schemaVersion": 1,
        }
        self._bucket(agency_id)[report_id] = record
        return DailyReport.from_record(report_id, record)

    def get(self, agency_id, report_id):
        from app.models.reporting import DailyReport

        rec = self._bucket(agency_id).get(report_id)
        return DailyReport.from_record(report_id, rec) if rec else None

    def require(self, agency_id, report_id):
        found = self.get(agency_id, report_id)
        if found is None:
            raise AppError("REPORT_NOT_FOUND", "Daily report not found.", 404)
        return found

    def update(self, agency_id, report_id, changes):
        self.require(agency_id, report_id)
        self._bucket(agency_id)[report_id].update({**changes, "updatedAt": server_now()})
        return self.get(agency_id, report_id)

    def list_reports(self, agency_id, *, author_uid=None, date=None,
                     client_id=None, cursor=None, limit=25):
        from app.models.reporting import DailyReport

        rows = list(self._bucket(agency_id).values())
        if author_uid:
            rows = [r for r in rows if r.get("authorUid") == author_uid]
        if date:
            rows = [r for r in rows if r.get("date") == date]
        if client_id:
            rows = [r for r in rows if r.get("clientId") == client_id]
        rows.sort(key=lambda r: str(r.get("date", "")), reverse=True)
        items = [DailyReport.from_record(_id_of(self._bucket(agency_id), r), r)
                 for r in rows[:limit]]
        return items, None


class FakeTimeEntryRepository:
    def __init__(self) -> None:
        self.store: dict[str, dict[str, dict[str, Any]]] = {}
        self._seq = 0

    def _bucket(self, agency_id: str) -> dict[str, dict[str, Any]]:
        return self.store.setdefault(agency_id, {})

    def create(self, agency_id, *, uid, date, hours, note="", client_id=None,
               task_id=None, entry_id=None):
        from app.models.reporting import TimeEntry

        self._seq += 1
        entry_id = entry_id or f"ent-{self._seq:05d}"
        now = server_now()
        record = {
            "agencyId": agency_id, "uid": uid, "date": date, "hours": hours,
            "note": note, "clientId": client_id, "taskId": task_id,
            "createdAt": now, "updatedAt": now, "schemaVersion": 1,
        }
        self._bucket(agency_id)[entry_id] = record
        return TimeEntry.from_record(entry_id, record)

    def get(self, agency_id, entry_id):
        from app.models.reporting import TimeEntry

        rec = self._bucket(agency_id).get(entry_id)
        return TimeEntry.from_record(entry_id, rec) if rec else None

    def require(self, agency_id, entry_id):
        found = self.get(agency_id, entry_id)
        if found is None:
            raise AppError("TIME_ENTRY_NOT_FOUND", "Time entry not found.", 404)
        return found

    def update(self, agency_id, entry_id, changes):
        self.require(agency_id, entry_id)
        self._bucket(agency_id)[entry_id].update({**changes, "updatedAt": server_now()})
        return self.get(agency_id, entry_id)

    def delete(self, agency_id, entry_id) -> None:
        self.require(agency_id, entry_id)
        self._bucket(agency_id).pop(entry_id)

    def list_entries(self, agency_id, *, uid=None, date_from=None, date_to=None,
                     client_id=None, cursor=None, limit=50):
        from app.models.reporting import TimeEntry

        rows = list(self._bucket(agency_id).values())
        if uid:
            rows = [r for r in rows if r.get("uid") == uid]
        if client_id:
            rows = [r for r in rows if r.get("clientId") == client_id]
        if date_from:
            rows = [r for r in rows if str(r.get("date", "")) >= date_from]
        if date_to:
            rows = [r for r in rows if str(r.get("date", "")) <= date_to]
        rows.sort(key=lambda r: (str(r.get("date", "")), str(r.get("createdAt", ""))),
                  reverse=True)
        items = [TimeEntry.from_record(_id_of(self._bucket(agency_id), r), r)
                 for r in rows[:limit]]
        return items, None

    def total_hours(self, agency_id, *, uid=None, date_from=None, date_to=None):
        items, _ = self.list_entries(agency_id, uid=uid, date_from=date_from,
                                     date_to=date_to, limit=500)
        return round(sum(e.hours for e in items), 2)
